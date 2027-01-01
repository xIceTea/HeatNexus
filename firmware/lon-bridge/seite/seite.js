const sprache=navigator.language.slice(0,2),t=T[sprache]||T.en,$=id=>document.getElementById(id);
document.documentElement.lang=T[sprache]?sprache:"en";
for(const e of document.querySelectorAll("[data-t]"))e.textContent=t[e.dataset.t];
const mit=(text,werte)=>text.replace(/\{(\w)\}/g,(_,k)=>werte[k]);
/* Auf Niederländisch gibt es die Anleitung nicht. */
const ANLEITUNG="https://xicetea.github.io/HeatNexus/lon-bridge/"+(sprache==="de"?"anschluss#sicherheit":"en/wiring#safety");

/* Die Stellen 7 bis 10 der Programmkennung sind die Geräteklasse. Was hier fehlt, behält seine Nummer. */
const KESSEL={1203:"JetWIN",1403:"BioWIN",1404:"SilvaWIN",1407:"FireWIN",1409:"LogWIN","140A":"VarioWIN","140B":"BioWIN XL","140C":"BioWIN 2",
  1414:"PuroWIN",1415:"BioWIN 2",1416:"AeroWIN",1417:"AeroWIN EVO",2009:"LogWIN 2",2016:"AeroWIN Deluxe",2101:"Infinity PLUS",2102:"Infinity PLUS"};
const ANDERE={"1C01":t.heizkreis,"1D01":t.heizkreis,1202:"ZSP",1903:"InfoWIN Touch",2201:"InfoWIN Touch",2202:"InfoWIN Touch",2203:"InfoWIN+"};
function geraete(s){
  const liste=s.geraete.map(g=>{const k=g.programm.slice(6,10),kessel=KESSEL[k];return{nr:g.knoten,name:kessel||ANDERE[k]||t.geraet,rang:kessel?0:ANDERE[k]?1:2}});
  return liste.sort((a,b)=>a.rang-b.rang||a.nr-b.nr);
}

/* --- Aufrufe --- */

let vergeht;
function melden(text,sekunden){
  clearTimeout(vergeht);$("meldung").textContent=text;
  if(sekunden)vergeht=setTimeout(()=>melden(""),sekunden*1000);
}
async function rufen(pfad,rumpf,frist=30){
  const signal=AbortSignal.timeout(frist*1000);
  const antwort=await fetch(pfad,rumpf===undefined?{signal}:{method:"POST",signal,headers:{"X-HeatNexus":"1"},body:rumpf});
  if(!antwort.ok)throw new Error(antwort.status);
  return antwort;
}
const versuchen=tun=>async e=>{e?.preventDefault?.();try{await tun(e)}catch{melden(t.fehlt)}};
const grund=texte=>f=>melden(texte[f.message]||t.fehlt);
/* Was an einer Eingabe falsch ist, steht unter dem Feld. */
const beanstanden=(formular,text)=>{formular.querySelector(".fehler").textContent=text};
/* fetch nennt beim Senden keinen Fortschritt. */
const hochladen=(pfad,datei,fortschritt)=>new Promise((gut,schlecht)=>{
  const x=new XMLHttpRequest();x.open("POST",pfad);x.setRequestHeader("X-HeatNexus","1");
  x.upload.onprogress=e=>fortschritt(Math.floor(100*e.loaded/e.total));
  x.onload=()=>x.status===200?gut():schlecht(new Error(x.status));x.onerror=()=>schlecht(new Error("weg"));x.send(datei);
});
function fragen(titel,text,taste){
  const d=$("frage");d.querySelector("h2").textContent=titel;d.querySelector("p").textContent=text;d.querySelector("[value=ja]").textContent=taste;
  d.returnValue="";d.showModal();
  return new Promise(r=>{d.onclose=()=>r(d.returnValue==="ja")});
}

/* --- Zustand --- */

const zeit=s=>s>90?Math.ceil(s/60)+" min":s+" s";
const dauer=s=>s<3600?Math.floor(s/60)+" min":s<86400?Math.floor(s/3600)+" h":Math.floor(s/86400)+" "+(s<172800?t.tag:t.tage);
const signal=s=>s>=-67?"gut":s>=-75?"mittel":"schwach";
/* Ein abgezogenes Kabel ändert am Sender nichts; im Betrieb ist es auf einem Bus aber nie so lange still. */
const STILLE=180;
const gesperrt=s=>s.sender==="belegt"||s.sender==="stoerung";
const TON={frei:"gut",hoert:"akzent",aus:"leise",still:"warnung",bitrate:"warnung",belegt:"fehler",stoerung:"fehler"};
const ZEICHEN={gut:"✓",akzent:"…",leise:"–",warnung:"!",fehler:"!"};

/* Was am meisten zählt, steht oben: erst das Netz, dann der Sender, dann HeatNexus. */
function gesamt(s){
  if(!s.wlan.verbunden)return["warnung",t.z_heimnetz,wlantext(s).text];
  if(s.sender==="frei"&&s.stille>STILLE)return["warnung",t.z_still,t.z_still_text];
  if(s.sender!=="frei")return[TON[s.sender],mit(t["z_"+s.sender],{z:zeit(s.wartet)}),t["z_"+s.sender+"_text"]];
  if(s.neustart==="unterspannung")return["warnung",t.z_strom,t.z_strom_text];
  return s.heatnexus?["gut",t.z_gut,t.z_gut_text]:["warnung",t.z_getrennt,t.z_getrennt_text];
}
function lage(ton,titel,text,taste,anschluss=false){
  const e=$("lage"),knopf=e.querySelector("button");e.style.setProperty("--ton",`var(--${ton})`);
  setzen(e.querySelector(".punkt"),ZEICHEN[ton]);setzen(e.querySelector("h2"),titel);setzen(e.querySelector("p"),text);e.querySelector("a").hidden=!anschluss;
  knopf.hidden=!taste;if(taste){setzen(knopf,taste[0]);knopf.onclick=taste[1]}
}
for(const a of document.querySelectorAll("a[data-t=heizung_anleitung]"))a.href=ANLEITUNG;
/* Nur Geändertes schreiben, sonst läse ein Vorleseprogramm den Zustand alle drei Sekunden vor. */
function setzen(e,text){if(e.textContent!==String(text))e.textContent=text}

/* --- WLAN --- */

let gewollt="",gezeigt="";
/* Ergebnis der letzten Probe; ohne Probe, wie es um das gespeicherte WLAN steht. */
function wlantext(s){
  const w=s.wlan,probe=w.probe==="laeuft"||w.probe==="gelungen"&&w.verbunden||w.probe==="gescheitert"&&(!w.verbunden||gewollt===w.probeName);
  const art=probe?(w.probe==="gescheitert"?w.probeGrund:w.probe):w.verbunden&&w.name?"verbunden":w.eingerichtet?w.grund||"laeuft":"keins";
  return{art,text:mit(t["w_"+art]||t.w_abgelehnt,{n:probe?w.probeName:w.name})};
}
function wlan(s){
  const{art,text}=wlantext(s),p=$("wlanlage"),a=$("adressen"),fehler=!["keins","verbunden","gelungen","laeuft"].includes(art);
  setzen(p,art==="gelungen"?mit(t.w_verbunden,{n:s.wlan.probeName}):text);
  p.style.color=fehler?"var(--fehler)":"";
  $("verbinden").disabled=art==="laeuft";
  const neu=art==="gelungen"?text+s.adresse:"";
  if(neu!==gezeigt){
    gezeigt=neu;a.textContent=text;$("schluessel").value="";
    for(const ort of[s.name+".local",s.adresse])a.append(verweis("http://"+ort,"http://"+ort));
  }
  a.hidden=!neu;
}
function verweis(ziel,text){const a=document.createElement("a");a.href=ziel;a.textContent=text;return a}
async function netzesuchen(){
  const n=$("netz"),vorher=n.value;$("netzsuche").disabled=true;n.replaceChildren(new Option(t.wlan_sucht,""));
  let liste=[];
  try{liste=await(await rufen("/api/netze")).json()}catch{}
  n.replaceChildren(new Option(t.wlan_waehlen,""),...liste.map(x=>new Option(x,"n"+x)),new Option(t.wlan_anderes,"a"));
  n.value=vorher&&[...n.options].some(o=>o.value===vorher)?vorher:liste.length?"":"a";
  $("netzsuche").disabled=false;anderes();
}
/* Davor ein Buchstabe, damit kein Netzname mit der Wahl „Anderer Name“ verwechselt wird. */
function anderes(){$("anderes").hidden=$("netz").value!=="a"}

/* --- Einrichtung --- */

function schritt(id,fertig,jetzt,stand){
  const e=$(id);e.classList.toggle("fertig",fertig);e.classList.toggle("jetzt",jetzt);
  setzen(e.querySelector(".stand"),stand);
}
function einrichten(s){
  const netz=s.wlan.eingerichtet&&s.wlan.verbunden,frei=s.sender==="frei",kessel=geraete(s).find(g=>!g.rang)?.name;
  const leer=frei&&gesucht&&!s.sucht&&!s.geraete.length,stumm=!s.rahmen,aus=s.sender==="aus"&&!!s.board,bereit=aus&&!stumm;
  schritt("s-wlan",netz,!netz,netz?s.wlan.name:"");
  schritt("s-heizung",netz&&frei&&!leer,netz&&(!frei||leer),frei&&!leer?kessel||t.heizung_an:"");
  schritt("s-heatnexus",s.heatnexus,netz&&frei&&!s.heatnexus,s.heatnexus?t.koppeln_da:netz&&frei?t.koppeln_wartet:"");
  /* Der Zustand im zweiten Schritt: Überschrift, Text, Farbe der Überschrift. */
  const art=!s.board||frei&&!leer?"":leer?"leer":s.sender!=="aus"?s.sender:bereit?"bereit":s.bitrate?"bitrate":s.fehler?"gestoert":"stumm";
  const[titel,text]=t["z_"+art]?[mit(t["z_"+art],{z:zeit(s.wartet)}),t["heizung_"+art]||t["z_"+art+"_text"]]:[t[`heizung_${art}_titel`],t["heizung_"+art]];
  const e=$("heizung-lage"),ton={leer:"warnung",gestoert:"warnung",bitrate:"warnung"}[art]||(s.sender==="hoert"?"":TON[art]);
  e.hidden=!art;
  if(art){setzen(e.querySelector("h3"),titel);setzen(e.querySelector("p"),text);e.querySelector("h3").style.color=ton?`var(--${ton})`:"";e.querySelector("a").hidden=art==="hoert"||art==="bitrate"}
  $("boards").hidden=!!s.board;$("heizung-nutzen").hidden=!bereit;
  $("heizung-ein").hidden=!(bereit||gesperrt(s));$("heizung-suchen").hidden=!leer;$("heizung-aus").hidden=s.sender!=="hoert";
}

/* Die Tasten entstehen einmal; ihre Namen kommen aus der Firmware. */
let boards="";
function boardtasten(s){
  setzen($("wert-board"),s.boards.find(b=>b.kennung===s.board)?.name??"–");
  $("zeile-board").hidden=!s.board||s.boards.length<2;
  if(boards===s.board+s.boards.length)return;
  boards=s.board+s.boards.length;
  for(const ort of[$("boards"),$("andere-boards")]){
    ort.querySelectorAll("button").forEach(b=>b.remove());
    for(const b of s.boards.filter(b=>b.kennung!==s.board)){
      const taste=document.createElement("button");taste.type="button";taste.textContent=s.board?mit(t.board_andere,{n:b.name}):b.name;taste.onclick=boardwaehlen(b,!!s.board);ort.append(taste);
    }
  }
}

/* --- Betrieb --- */

function zeilen(s){
  const w=[["v_rahmen",s.rahmen],["v_fehler",s.fehler],["v_gesendet",s.gesendet],["v_fristen",s.fristen],
    ["v_signal",s.wlan.verbunden&&s.signal?s.signal+" dBm":"–"],["v_adresse",s.adresse||"–"],["v_board",s.boards.find(b=>b.kennung===s.board)?.name??"–"],["v_laeuft",dauer(s.laeuft)],["v_start",t["s_"+s.neustart]]];
  paare($("werte"),w.map(([n,x])=>["dt",t[n],"dd",x]),"div");
}
function paare(ziel,liste,art){
  ziel.replaceChildren(...liste.map(([a,x,b,y])=>{const z=document.createElement(art),m=document.createElement(a),n=document.createElement(b);m.textContent=x;n.textContent=y;z.append(m,n);return z}));
}
let heimnetz=null;
function betrieb(s){
  const[ton,titel,text]=gesamt(s);
  /* Ohne Heimnetz ist das WLAN das Nächste, aber nur einmal: Wer es zuklappt, will es zu haben. */
  if(heimnetz!==s.wlan.verbunden){heimnetz=s.wlan.verbunden;if(!heimnetz)$("zeile-wlan").open=true}
  const anschluss=s.wlan.verbunden&&(titel===t.z_still||gesperrt(s));
  if(!neustartBis)lage(ton,titel,text,s.wlan.verbunden&&(s.sender==="aus"||gesperrt(s))&&[t.sender_ein,schalten(true)],anschluss);
  paare($("geraete"),geraete(s).map(g=>["b",g.name,"span",mit(t.nummer,{n:g.nr})]),"li");
  $("geraete").hidden=!s.geraete.length;$("keine").hidden=!!s.geraete.length;
  $("suchen").hidden=s.sender!=="frei";$("suchen").disabled=s.sucht;setzen($("suchen"),s.sucht?t.geraete_sucht:t.geraete_suchen);
}
function einstellungen(s){
  setzen($("wert-wlan"),s.wlan.verbunden?s.wlan.name+(s.signal?" · "+t["wlan_"+signal(s.signal)]:""):"–");
  $("zeile-sender").hidden=!fertig&&!ein;
  setzen($("wert-sender"),s.sender==="aus"?t.sender_ab:s.sender==="hoert"?mit(t.sender_wartet,{z:zeit(s.wartet)}):gesperrt(s)?t.sender_gesperrt:t.sender_an);
  setzen($("wert-firmware"),s.fassung);
  setzen($("schalter"),ein?t.sender_aus:t.sender_ein);
  const schwach=s.wlan.verbunden&&s.signal&&signal(s.signal)==="schwach",text=rueckfall||(schwach?t.wlan_schwach_rat:"");
  $("hinweis").hidden=!text;setzen($("hinweis"),text);
  zeilen(s);
}

/* --- Ablauf --- */

let ein=false,start=0,name="",platz="",vorUpdate="",rueckfall="",gesucht=false,zaehlen=false,neustartBis=0,fertig=null,imSchritt=null;
function zeigen(s){
  name=s.name;platz=s.platz;ein=s.sender!=="aus"&&!gesperrt(s);
  /* Die Laufzeit allein verriete einen Neustart kurz nach dem vorigen nicht. */
  const seit=Date.now()/1000-s.laeuft;
  if(start&&seit-start>5){
    rueckfall=vorUpdate&&s.platz===vorUpdate?mit(t.firmware_alt,{v:s.fassung}):"";
    if(vorUpdate&&!rueckfall)melden(mit(t.firmware_neu,{v:s.fassung}),8);else melden("");
    vorUpdate="";neustartBis=0;gesucht=false;
  }
  if(Date.now()>neustartBis)neustartBis=0;
  if(!start||seit-start>5)start=seit;
  const war=fertig;fertig=s.gekoppelt&&!!s.board;
  if(war===false&&fertig)melden(t.fertig,8);
  if(war!==fertig){$("einrichten").hidden=fertig;$("betrieb").hidden=!fertig;$("einstellungen").hidden=false}
  /* Das Formular gibt es einmal: im ersten Schritt, danach bei den Einstellungen. */
  const offen=!fertig&&!(s.wlan.eingerichtet&&s.wlan.verbunden);
  if(imSchritt!==offen){imSchritt=offen;document.body.classList.toggle("ohne-wlan",offen);$(offen?"platz-schritt":"platz-liste").append($("wlan"))}
  $("werk").hidden=!fertig&&!s.wlan.eingerichtet;
  setzen($("name"),"LON-Bridge "+s.name.slice(-4));
  wlan(s);boardtasten(s);einstellungen(s);
  if(fertig)betrieb(s);else einrichten(s);
  if(zaehlen&&!s.sucht){zaehlen=false;const n=s.geraete.length;melden(n===1?t.geraete_eins:n?mit(t.geraete_zahl,{n}):t.geraete_null,5)}
  /* Nach einem Start ist die Liste leer; die Suche zeigt auch, ob die Heizung antwortet. */
  if(!gesucht&&!neustartBis&&s.sender==="frei"&&!s.geraete.length){gesucht=true;rufen("/api/suchen","").catch(()=>{})}
}
const auffrischen=async()=>zeigen(await(await rufen("/api/stand",undefined,8)).json());
/* Eine übertragene Firmware hält die Bridge beschäftigt, ein Neustart dauert einige Sekunden. */
const WEG=15000;
let laedt=false,gehoert=Date.now();
async function laufend(){
  try{if(!laedt)await auffrischen();if($("meldung").textContent===t.weg)melden("");gehoert=Date.now()}
  catch(f){
    if(f.message==="401"){if(fertig)lage("warnung",t.anmelden,t.anmelden_text,[t.neu_laden,()=>location.reload()]);melden(fertig?"":t.anmelden_text)}
    else if(Date.now()>neustartBis&&Date.now()-gehoert>WEG){if(fertig)lage("fehler",t.weg,t.z_weg_text);else if(!$("meldung").textContent)melden(t.weg)}
  }
  setTimeout(laufend,3000);
}

/* Bis die Bridge wieder antwortet, gilt der letzte Zustand nicht mehr. */
function startet(meldung=t.startet){neustartBis=Date.now()+60000;melden(meldung);if(fertig)lage("akzent",t.startet,t.startet_text)}

/* --- Bedienung --- */

const boardwaehlen=(b,wechsel)=>versuchen(async()=>{
  if(wechsel&&!await fragen(mit(t.board_frage,{n:b.name}),t.board_wechsel,t.board_taste))return;
  try{await rufen("/api/board",JSON.stringify({kennung:b.kennung}));if(wechsel)startet();await auffrischen()}
  catch(f){grund({409:t.firmware_409})(f)}
});
const schalten=an=>versuchen(async()=>{await rufen("/api/sender",JSON.stringify({ein:an}));await auffrischen()});
$("schalter").onclick=e=>schalten(!ein)(e);
$("heizung-ein").onclick=schalten(true);$("heizung-aus").onclick=schalten(false);
$("heizung-suchen").onclick=$("suchen").onclick=versuchen(async()=>{await rufen("/api/suchen","");await auffrischen();zaehlen=true});
$("netz").onchange=()=>{anderes();($("anderes").hidden?$("schluessel"):$("ssid")).focus()};
$("netzsuche").onclick=netzesuchen;
$("sehen").onchange=e=>{$("schluessel").type=e.target.checked?"text":"password"};
$("zugang-sehen").onchange=e=>{for(const f of["neu","nochmal"])$("zugang")[f].type=e.target.checked?"text":"password"};
$("wlan").onsubmit=versuchen(async()=>{
  const wahl=$("netz").value,ssid=wahl==="a"?$("ssid").value:wahl.slice(1);
  if(!ssid)return(wahl==="a"?$("ssid"):$("netz")).focus();
  gewollt=ssid;
  try{await rufen("/api/wlan",JSON.stringify({ssid,passwort:$("schluessel").value}));melden("");await auffrischen()}
  catch(f){grund({400:mit(t.w_passwort,{n:ssid}),409:mit(t.w_laeuft,{n:ssid})})(f)}
});
$("zugang").onsubmit=versuchen(async e=>{
  const f=e.target;beanstanden(f,"");if(f.neu.value!==f.nochmal.value)return beanstanden(f,t.passwort_ungleich);
  try{await rufen("/api/passwort",JSON.stringify({neu:f.neu.value}));f.reset();$("zugang-sehen").onchange({target:{checked:false}});startet(t.passwort_gespeichert)}catch(x){beanstanden(f,x.message==="400"?t.passwort_ungueltig:t.fehlt)}
});
$("sichern").onclick=versuchen(async()=>{
  const inhalt=await(await rufen("/api/sichern",JSON.stringify({passwoerter:$("geheim").checked}))).text(),a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([inhalt],{type:"application/json"}));a.download=name+"-sicherung.json";a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),10000);
});
const ART="heatnexus-lon-sicherung";
let sicherung;
async function wiederherstellen(passwort){
  beanstanden($("oeffnen"),"");
  try{await rufen("/api/wiederherstellen",JSON.stringify({sicherung,passwort}));$("oeffnen").reset();$("oeffnen").hidden=true;startet()}
  catch(f){if(f.message==="403")beanstanden($("oeffnen"),t.oeffnen_falsch);else grund({400:t.zurueck_ungueltig})(f)}
}
$("zurueck").onclick=()=>$("sicherung").click();
$("sicherung").onchange=versuchen(async e=>{
  const d=e.target.files[0];if(!d)return;
  const inhalt=await d.text();e.target.value="";$("oeffnen").hidden=true;melden("");
  try{sicherung=JSON.parse(inhalt)}catch{sicherung=null}
  if(sicherung?.art!==ART)return melden(t.zurueck_ungueltig);
  beanstanden($("oeffnen"),"");if(sicherung.geheim){$("oeffnen").hidden=false;$("oeffnen").passwort.focus()}
  else if(await fragen(t.zurueck_frage,t.zurueck_folge,t.zurueck))await wiederherstellen();
});
$("oeffnen").onsubmit=versuchen(e=>wiederherstellen(e.target.passwort.value));
/* Der Kopf der Datei nennt Programm und Fassung; die Prüfsumme prüft erst die Bridge. */
async function fassungLesen(datei){
  const b=new Uint8Array(await datei.slice(0,112).arrayBuffer()),wort=von=>new TextDecoder().decode(b.slice(von,von+32)).split("\0")[0];
  return b[0]===0xE9&&wort(80)==="heatnexus-lon"?wort(48):"";
}
$("firmware").onclick=()=>$("datei").click();
$("datei").onchange=versuchen(async e=>{
  const d=e.target.files[0];if(!d)return;
  const neu=await fassungLesen(d);e.target.value="";melden("");
  if(!neu)return melden(t.firmware_fremd);
  if(!await fragen(mit(t.firmware_frage,{a:$("wert-firmware").textContent,n:neu}),t.firmware_folge,t.firmware_taste))return;
  $("firmware").disabled=laedt=true;rueckfall="";if(fertig)lage("akzent",t.firmware_lage,t.firmware_lage_text);
  try{await hochladen("/api/firmware",d,p=>melden(mit(t.firmware_laedt,{p})));vorUpdate=platz;startet()}
  catch(f){melden(t["firmware_"+f.message]||t.fehlt)}
  finally{$("firmware").disabled=laedt=false}
});
$("diagnose").onclick=()=>{location.href="/api/diagnose"};
$("neustart").onclick=versuchen(async()=>{await rufen("/api/neustart","");startet()});
$("werk").onclick=versuchen(async()=>{if(await fragen(t.werk_frage,t.werk_folge,t.werk)){await rufen("/api/zuruecksetzen","");startet()}});
laufend().then(netzesuchen);
