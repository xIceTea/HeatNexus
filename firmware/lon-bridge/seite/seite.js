const sprache=navigator.language.slice(0,2),t=T[sprache]||T.en,$=id=>document.getElementById(id);
document.documentElement.lang=T[sprache]?sprache:"en";
for(const e of document.querySelectorAll("[data-t]"))e.textContent=t[e.dataset.t];
const mit=(text,werte)=>text.replace(/\{(\w)\}/g,(_,k)=>werte[k]);
/* Auf Niederländisch gibt es die Anleitung nicht. */
const ANLEITUNG="https://xicetea.github.io/HeatNexus/lon-bridge/"+(sprache==="de"?"":"en/");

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
  const signal=AbortSignal.timeout(frist*1000),method=rumpf===undefined?"GET":"POST";
  for(let versuch=0;;versuch++){
    const mit=schluessel,kopf=ausweis(method,pfad),antwort=await fetch(pfad,{method,signal,credentials:"omit",headers:kopf,body:rumpf});
    if(antwort.ok)return antwort;
    if(antwort.status!==401||!nachweisen(antwort,kopf.Authorization&&mit))throw new Error(antwort.status);
    /* Der Zufallswert verfiel jedes Mal: Über das Passwort sagt das nichts. */
    if(versuch===3)throw new Error("weg");
  }
}

/* --- Anmeldung --- */

/* HTTP Digest wie im Browser, aber ohne dessen Fenster: Das verlangte auch einen Benutzernamen, und der ist immer derselbe.
 * MD5 gehört zum Verfahren, und ohne HTTPS bietet der Browser dem Skript keine Prüfsummen an. */
const BEREICH="HeatNexus LON-Bridge";
function md5(text){
  const b=[...new TextEncoder().encode(text)],bits=b.length*8,z=[0x67452301,0xefcdab89,0x98badcfe,0x10325476];
  b.push(128);while(b.length%64!==56)b.push(0);
  for(let i=0;i<8;i++)b.push(Math.floor(bits/2**(8*i))%256);
  for(let o=0;o<b.length;o+=64){
    const wort=i=>b[o+4*i]|b[o+4*i+1]<<8|b[o+4*i+2]<<16|b[o+4*i+3]<<24;
    let[a,p,c,d]=z;
    for(let i=0;i<64;i++){
      const r=i>>4,f=[p&c|~p&d,p&d|c&~d,p^c^d,c^(p|~d)][r],g=[i,5*i+1,3*i+5,7*i][r]%16,s=[[7,12,17,22],[5,9,14,20],[4,11,16,23],[6,10,15,21]][r][i%4];
      const x=a+f+wort(g)+Math.floor(Math.abs(Math.sin(i+1))*2**32)|0;
      [a,p,c,d]=[d,p+(x<<s|x>>>32-s)|0,p,c];
    }
    [a,p,c,d].forEach((v,i)=>{z[i]=z[i]+v|0});
  }
  return z.map(v=>[0,8,16,24].map(s=>(v>>>s&255).toString(16).padStart(2,"0")).join("")).join("");
}
const schluesselAus=passwort=>md5(`admin:${BEREICH}:${passwort}`);
/* Der Schlüssel gilt, bis der Browser geschlossen wird. `danach` gilt ab dem Neustart nach einer Änderung des Passworts. */
const merker=tun=>{try{return tun(sessionStorage)}catch{return null}};
let schluessel=merker(s=>s.getItem("schluessel"))||"",danach="",zufall="",zaehler=0;
function merken(neu){schluessel=neu;danach="";merker(s=>neu?s.setItem("schluessel",neu):s.removeItem("schluessel"))}
function ausweis(methode,pfad){
  const kopf={"X-HeatNexus":"seite"};
  if(schluessel&&zufall){
    const nc=(++zaehler).toString(16).padStart(8,"0"),eigen=Math.random().toString(16).slice(2);
    const antwort=md5([schluessel,zufall,nc,eigen,"auth",md5(methode+":"+pfad)].join(":"));
    kopf.Authorization=`Digest username="admin", realm="${BEREICH}", nonce="${zufall}", uri="${pfad}", qop=auth, nc=${nc}, cnonce="${eigen}", response="${antwort}"`;
  }
  return kopf;
}
/* Nach einem 401: false, wenn das Passwort falsch ist. Sonst lohnt ein neuer Versuch mit dem neuen Zufallswert. */
function nachweisen(antwort,mit){
  const frage=antwort.headers.get("WWW-Authenticate")||"";
  zufall=/nonce="(\w+)"/.exec(frage)?.[1]||"";zaehler=0;
  if(mit!==schluessel||frage.includes("stale=true"))return!!schluessel&&!!zufall;
  if(danach)merken(danach);else return false;
  return true;
}
function abmelden(text=""){
  merken("");$("frage").close("");document.body.classList.add("zu");$("anmeldung").hidden=false;
  const f=$("login");f.reset();f.passwort.type="password";beanstanden(f,text,f.passwort);if(text)f.passwort.removeAttribute("aria-invalid");
}
$("login").onsubmit=async e=>{
  e.preventDefault();const f=e.target,taste=f.querySelector("button");
  if(!f.passwort.value)return beanstanden(f,t.login_leer,f.passwort);
  beanstanden(f,"");taste.disabled=true;merken(schluesselAus(f.passwort.value));
  try{await rufen("/api/stand",undefined,8);f.reset();$("anmeldung").hidden=true;document.body.classList.remove("zu");starten()}
  catch(x){merken("");beanstanden(f,x.message==="401"?t.login_falsch:t.weg,f.passwort)}
  taste.disabled=false;
};

/* --- Meldungen --- */

/* Jeder neue Auftrag räumt die Meldung des vorigen weg. */
const versuchen=tun=>async e=>{e?.preventDefault?.();melden("");try{await tun(e)}catch(f){grund({})(f)}};
const warum=(f,texte)=>texte[f.message]||(f.message==="409"&&letzter?.probe?t.firmware_409:t.fehlt);
const grund=texte=>f=>melden(warum(f,texte));
/* Was an einer Eingabe falsch ist, steht unter dem Feld. */
/* Mit `feld` springt die Eingabe dorthin, und das Vorleseprogramm nennt den Fehler zum Feld. */
function beanstanden(formular,text,feld){
  const e=formular.querySelector(".fehler");e.textContent=text;e.id||=formular.id+"-fehler";
  for(const f of formular.elements){f.removeAttribute("aria-invalid");f.removeAttribute("aria-describedby")}
  if(feld){feld.ariaInvalid=true;feld.setAttribute("aria-describedby",e.id);feld.focus()}
}
/* fetch nennt beim Senden keinen Fortschritt. */
const hochladen=(pfad,datei,fortschritt)=>new Promise((gut,schlecht)=>{
  const x=new XMLHttpRequest();x.open("POST",pfad);for(const[k,v]of Object.entries(ausweis("POST",pfad)))x.setRequestHeader(k,v);
  x.upload.onprogress=e=>fortschritt(Math.floor(100*e.loaded/e.total));
  x.onload=()=>x.status===200?gut():schlecht(new Error(x.status));x.onerror=x.ontimeout=()=>schlecht(new Error("weg"));x.timeout=320000;x.send(datei);
});
function fragen(titel,text,taste,gefahr=false){
  const d=$("frage"),ja=d.querySelector("[value=ja]");d.querySelector("h2").textContent=titel;d.querySelector("p").textContent=text;ja.textContent=taste;ja.classList.toggle("gefahr",gefahr);
  d.returnValue="";d.showModal();
  return new Promise(r=>{d.onclose=()=>r(d.returnValue==="ja")});
}

/* --- Zustand --- */

/* In Minuten, sonst läse ein Vorleseprogramm jede neue Sekunde vor. */
const zeit=s=>Math.max(1,Math.ceil(s/60))+" min";
const dauer=s=>s<3600?Math.floor(s/60)+" min":s<86400?Math.floor(s/3600)+" h":Math.floor(s/86400)+" "+(s<172800?t.tag:t.tage);
const signal=s=>s>=-67?"gut":s>=-75?"mittel":"schwach";
/* Ein abgezogenes Kabel ändert am Sender nichts; im Betrieb ist es auf einem Bus aber nie so lange still. */
const STILLE=180;
/* Seit dem Start kam gar nichts an: Auf dem falschen Board bliebe das für immer so. */
const falschesBoard=s=>!s.rahmen&&s.boards.length>1;
/* Nach der Wartezeit war noch nie etwas zu hören, oder es ist seit einigen Minuten still. */
const verstummt=s=>s.sender==="still"||s.sender==="frei"&&s.stille>STILLE;
const gesperrt=s=>s.sender==="belegt"||s.sender==="stoerung";
/* Eine Stunde ohne weiteren Einbruch heißt: Es war ein einzelner. */
const schwachesNetzteil=s=>s.neustart==="unterspannung"&&s.laeuft<3600;
const heimname=s=>s.name+".local";
const adressen=s=>[heimname(s),s.adresse];
const zuhause=s=>adressen(s).includes(location.host);
const TON={frei:"gut",hoert:"akzent",aus:"leise",still:"warnung",bitrate:"warnung",belegt:"fehler",stoerung:"fehler"};
const ZEICHEN={gut:"✓",akzent:"…",leise:"–",warnung:"!",fehler:"!"};

/* Was am meisten zählt, steht oben: erst das Netz, dann der Sender, dann HeatNexus. */
function gesamt(s){
  if(!s.wlan.verbunden)return["warnung",t.z_heimnetz,wlantext(s).text];
  if(verstummt(s))return["warnung",t.z_still,t.z_still_text+(falschesBoard(s)?" "+mit(t.board_gewaehlt,{n:boardname(s)})+".":"")];
  if(s.sender!=="frei")return[TON[s.sender],mit(t["z_"+s.sender],{z:zeit(s.wartet)}),t["z_"+s.sender+"_text"]];
  return s.heatnexus?["gut",t.z_gut,t.z_gut_text]:["warnung",t.z_getrennt,t.z_getrennt_text];
}
function lage(ton,titel,text,taste,anschluss=false){
  const e=$("lage"),knopf=e.querySelector("button");e.style.setProperty("--ton",`var(--${ton})`);
  setzen(e.querySelector(".punkt"),ZEICHEN[ton]);setzen(e.querySelector("h2"),titel);setzen(e.querySelector("p"),text);e.querySelector("a").hidden=!anschluss;
  knopf.hidden=!taste;knopf.classList.toggle("haupt",!zu);if(taste){setzen(knopf,taste[0]);knopf.onclick=taste[1]}
}
for(const a of document.querySelectorAll("a[data-t=heizung_anleitung]"))a.href=ANLEITUNG+(sprache==="de"?"anschluss#sicherheit":"wiring#safety");
document.querySelector("a[data-t=koppeln_anleitung]").href=ANLEITUNG+"home-assistant";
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
  p.hidden=fertig&&!gewollt&&!s.wlan.verbunden; /* steht dann schon oben */
  $("verbinden").disabled=art==="laeuft";
  const neu=art==="gelungen"?text+s.adresse:"",orte=adressen(s);
  if(neu!==gezeigt){
    gezeigt=neu;a.textContent=text;$("schluessel").value="";
    for(const ort of orte)a.append(verweis("http://"+ort,"http://"+ort));
  }
  /* Wer die Seite schon im Heimnetz offen hat, braucht die neue Adresse nicht. */
  a.hidden=!neu||fertig&&!gewollt||zuhause(s);
}
function verweis(ziel,text){const a=document.createElement("a");a.href=ziel;a.textContent=text;return a}
async function netzesuchen(){
  const n=$("netz"),vorher=n.value;if($("netzsuche").ariaDisabled==="true")return;
  $("netzsuche").ariaDisabled=true;n.replaceChildren(new Option(t.wlan_sucht,""));
  let liste=[];
  try{liste=await(await rufen("/api/netze")).json()}catch{}
  n.replaceChildren(new Option(t.wlan_waehlen,""),...liste.map(x=>new Option(x,"n"+x)),new Option(t.wlan_anderes,"a"));
  n.value=vorher&&[...n.options].some(o=>o.value===vorher)?vorher:liste.length?"":"a";
  $("netzsuche").ariaDisabled=false;anderes();
}
/* Davor ein Buchstabe, damit kein Netzname mit der Wahl „Anderer Name“ verwechselt wird. */
function anderes(){$("anderes").hidden=$("netz").value!=="a"}

/* --- Einrichtung --- */

function schritt(id,fertig,jetzt,stand){
  const e=$(id);e.classList.toggle("fertig",fertig);e.classList.toggle("jetzt",jetzt);
  setzen(e.querySelector(".stand"),stand);
}
function einrichten(s){
  const netz=s.wlan.eingerichtet&&s.wlan.verbunden,frei=s.sender==="frei"&&!verstummt(s),kessel=geraete(s).find(g=>!g.rang)?.name;
  /* Eine neue Suche nimmt das Ergebnis der vorigen nicht vorweg. */
  const leer=warLeer=frei&&gesucht&&!s.geraete.length&&(!s.sucht||warLeer),da=frei&&s.geraete.length>0,stumm=!s.rahmen,aus=s.sender==="aus"&&!!s.board,still=verstummt(s)||aus&&!stumm&&s.stille>STILLE,bereit=aus&&!stumm&&!still;
  schritt("s-wlan",netz,!netz,netz?s.wlan.name:"");
  schritt("s-heizung",netz&&da,netz&&!da,da?kessel||t.heizung_an:frei&&!leer?t.geraete_sucht:netz&&aus&&stumm&&!s.bitrate&&!s.fehler?t.heizung_wartet:"");
  schritt("s-heatnexus",s.heatnexus,netz&&da&&!s.heatnexus,s.heatnexus?t.koppeln_da:netz&&da?t.koppeln_wartet:"");
  /* Der Zustand im zweiten Schritt: Überschrift, Text, Farbe der Überschrift. */
  const art=!s.board||frei&&!leer?"":leer?"leer":still?"still":s.sender!=="aus"?s.sender:bereit?"bereit":s.bitrate?"bitrate":s.fehler?"gestoert":"stumm";
  const[titel,text]=t["z_"+art]?[mit(t["z_"+art],{z:zeit(s.wartet)}),t["heizung_"+art]||t["z_"+art+"_text"]]:[t[`heizung_${art}_titel`],t["heizung_"+art]];
  const e=$("heizung-lage"),ton={leer:"warnung",gestoert:"warnung",bitrate:"warnung"}[art]||(s.sender==="hoert"?"":TON[art]);
  e.hidden=!art;
  if(art){setzen(e.querySelector("h3"),titel);setzen(e.querySelector("p"),text);e.querySelector("h3").style.color=ton?`var(--${ton})`:"";e.querySelector("a").hidden=art==="hoert"||art==="bitrate"}
  $("boards").hidden=!!s.board;$("heizung-nutzen").hidden=!bereit;
  $("heizung-ein").hidden=!(bereit||zu);$("heizung-ein").classList.toggle("haupt",!zu);
  /* Auf dem falschen Board bliebe der Empfang für immer aus. */
  $("heizung-board").hidden=!(art==="stumm"||art==="gestoert"||art==="still"&&falschesBoard(s))||s.boards.length<2;setzen($("heizung-board").querySelector("p"),mit(t.board_gewaehlt,{n:boardname(s)}));
  $("heizung-suchen").hidden=!leer;suchtaste($("heizung-suchen"),s);$("heizung-aus").hidden=s.sender!=="hoert";
}

/* Nicht `disabled`, sonst verlöre die Tastatur ihren Platz. */
function suchtaste(e,s){e.ariaDisabled=s.sucht;setzen(e,s.sucht?t.geraete_sucht:t.geraete_suchen)}
let warLeer=false;
/* Die Tasten entstehen einmal; ihre Namen kommen aus der Firmware. */
let boards="";
const boardname=s=>s.boards.find(b=>b.kennung===s.board)?.name??"–";
function boardtasten(s){
  setzen($("wert-board"),boardname(s));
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
    ["v_signal",s.wlan.verbunden&&s.signal?s.signal+" dBm":"–"],["v_adresse",s.adresse||"–"],["v_board",boardname(s)],["v_laeuft",dauer(s.laeuft)],["v_start",t["s_"+s.neustart]]];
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
  if(!neustartBis&&!laedt)lage(ton,titel,text,s.wlan.verbunden&&(s.sender==="aus"||gesperrt(s)?[t.sender_ein,schalten(true)]:titel===t.z_still&&falschesBoard(s)&&[t.board_aendern,boardZeigen]),anschluss);
  paare($("geraete"),geraete(s).map(g=>["b",g.name,"span",mit(t.nummer,{n:g.nr})]),"li");
  $("geraete").hidden=!s.geraete.length;$("keine").hidden=!!s.geraete.length;
  $("suchen").hidden=s.sender!=="frei";suchtaste($("suchen"),s);
}
function einstellungen(s){
  setzen($("wert-wlan"),s.wlan.verbunden?s.wlan.name+(s.signal?" · "+t["wlan_"+signal(s.signal)]:""):"–");
  $("zeile-sender").hidden=!fertig&&!ein;
  setzen($("wert-sender"),s.sender==="aus"?t.sender_ab:s.sender==="hoert"?mit(t.sender_wartet,{z:zeit(s.wartet)}):gesperrt(s)?t.sender_gesperrt:t.sender_an);
  setzen($("wert-firmware"),s.fassung);
  setzen($("schalter"),ein?t.sender_aus:t.sender_ein);
  hinweisen(s.probe?mit(t.firmware_probe,{v:s.fassung}):bleibt||(schwachesNetzteil(s)?t.z_strom+" "+t.z_strom_text:s.wlan.verbunden&&s.signal&&signal(s.signal)==="schwach"?t.wlan_schwach_rat:""));
  zeilen(s);
}

/* Das Ergebnis eines Auftrags muss zu sehen sein, auch wenn die Taste dazu weit unten steht. */
function hinweisen(text){
  const e=$("hinweis"),neu=text&&e.textContent!==text;
  e.hidden=!text;setzen(e,text);
  if(neu&&(text===bleibt||letzter.probe))e.scrollIntoView({block:"center"});
}

/* --- Ablauf --- */

let letzter,zu=false,ein=false,start=0,name="",platz="",vorUpdate="",bleibt="",vorbei=false,mehr=false,gesucht=false,zaehlen=false,neustartBis=0,fertig=null,imSchritt=null;
function zeigen(s){
  if(vorbei)return;
  const aktiv=document.activeElement;
  const frisch=s!==letzter;letzter=s;zu=gesperrt(s);name=s.name;platz=s.platz;ein=s.sender!=="aus"&&!gesperrt(s);
  /* Die Laufzeit allein verriete einen Neustart kurz nach dem vorigen nicht. */
  const seit=Date.now()/1000-s.laeuft;
  if(start&&frisch&&seit-start>5){
    if(vorUpdate===s.platz){bleibt=mit(t.firmware_alt,{v:s.fassung});vorUpdate=""}
    melden("");neustartBis=0;gesucht=false;
  }
  if(!s.probe)for(const e of document.querySelectorAll(".fehler,#meldung"))if(e.textContent===t.firmware_409)e.textContent="";
  /* Erst nach der Probe steht fest, dass die neue Firmware bleibt. */
  if(vorUpdate&&vorUpdate!==s.platz&&!s.probe){vorUpdate="";melden(mit(t.firmware_neu,{v:s.fassung}),8)}
  if(Date.now()>neustartBis)neustartBis=0;
  if([t.passwort_gespeichert,t.passwort_geaendert].includes(bleibt)&&s.heatnexus&&!neustartBis)bleibt="";
  if(!start||frisch&&seit-start>5)start=seit;
  const war=fertig;fertig=s.gekoppelt&&!!s.board;
  if(war===false&&fertig)melden(t.fertig,8);
  if(war!==fertig){$("einrichten").hidden=fertig;$("betrieb").hidden=!fertig}
  /* Beim Einrichten lenkten die Einstellungen ab; eine Sicherung lässt sich dort trotzdem einspielen. */
  $("mehr").hidden=fertig||mehr;$("einstellungen").hidden=!fertig&&!mehr;
  /* Das Formular gibt es einmal: im ersten Schritt, danach bei den Einstellungen. */
  const offen=!fertig&&!(s.wlan.eingerichtet&&s.wlan.verbunden);
  if(imSchritt!==offen){imSchritt=offen;document.body.classList.toggle("ohne-wlan",offen);$(offen?"platz-schritt":"platz-liste").append($("wlan"));$("wlan").hidden=false}
  $("werk").hidden=!fertig&&!(mehr&&s.wlan.eingerichtet);
  setzen($("name"),"LON-Bridge "+s.name.slice(-4));
  wlan(s);boardtasten(s);einstellungen(s);
  if(fertig)betrieb(s);else einrichten(s);
  if(zaehlen&&!s.sucht){zaehlen=false;const n=s.geraete.length;melden(n===1?t.geraete_eins:n?mit(t.geraete_zahl,{n}):t.geraete_null,5)}
  /* Nach einem Start ist die Liste leer; die Suche zeigt auch, ob die Heizung antwortet. */
  if(!gesucht&&!neustartBis&&s.sender==="frei"&&!s.geraete.length){gesucht=true;rufen("/api/suchen","").catch(()=>{})}
  /* Verschwindet die Taste, auf der die Tastatur stand, geht es bei der Überschrift weiter. */
  if(aktiv!==document.body&&!aktiv.offsetParent)anspringen((fertig?$("lage"):document.querySelector(".jetzt"))?.querySelector("h2"));
}
function anspringen(e){if(e){e.tabIndex=-1;e.focus()}}
const auffrischen=async()=>zeigen(await(await rufen("/api/stand",undefined,8)).json());
/* Nach einem Auftrag: Er ist angenommen, auch wenn die Bridge gerade nicht antwortet. */
const nachsehen=()=>auffrischen().catch(()=>{});
/* Eine übertragene Firmware hält die Bridge beschäftigt, ein Neustart dauert einige Sekunden. */
const WEG=15000;
let laedt=false,gehoert=Date.now();
async function laufend(){
  if(vorbei)return;
  try{if(!laedt)await auffrischen();document.body.classList.remove("weg");if($("meldung").textContent===t.weg||gewollt&&$("meldung").textContent.includes(heimname(letzter)))melden("");gehoert=Date.now()}
  catch(f){
    if(f.message==="401"){melden("");return abmelden(letzter&&t.login_geaendert)}
    else if(Date.now()>neustartBis&&Date.now()-gehoert>WEG){document.body.classList.add("weg");wegmelden()}
  }
  setTimeout(laufend,3000);
}

/* Nach einem Wechsel des WLANs ist die Bridge woanders, nicht ausgefallen. Schon während der Probe steht
 * der neue Name im Stand, und wer sie über ihr eigenes WLAN geöffnet hat, muss danach auch wechseln. */
function wegmelden(){
  const umgezogen=gewollt&&letzter&&letzter.wlan.probe!=="gescheitert"&&
    (letzter.wlan.probe==="laeuft"||gewollt!==letzter.wlan.name||letzter.wlan.eigenes&&!zuhause(letzter));
  const titel=umgezogen?t.wechsel:t.weg,text=umgezogen?mit(t.wechsel_text,{n:gewollt,a:"http://"+heimname(letzter)}):mit(t.z_weg_text,{n:name});
  if(fertig){melden("");lage(umgezogen?"akzent":"fehler",titel,text)}else melden(umgezogen?text:titel);
}
/* Bis die Bridge wieder antwortet, gilt der letzte Zustand nicht mehr. */
function startet(meldung=t.startet){neustartBis=Date.now()+60000;melden(meldung);if(fertig)lage("akzent",t.startet,t.startet_text)}

/* --- Bedienung --- */

const boardwaehlen=(b,wechsel)=>versuchen(async()=>{
  if(wechsel&&!await fragen(mit(t.board_frage,{n:b.name}),t.board_wechsel,t.board_taste))return;
  await rufen("/api/board",JSON.stringify({kennung:b.kennung}));if(wechsel)startet();await nachsehen();
});
const schalten=an=>versuchen(async()=>{if(an&&zu&&!await fragen(t.sperre_frage,t.sperre_folge,t.sperre_taste))return;await rufen("/api/sender",JSON.stringify({ein:an}));await nachsehen()});
$("schalter").onclick=e=>schalten(!ein)(e);
$("heizung-ein").onclick=schalten(true);$("heizung-aus").onclick=schalten(false);
$("heizung-suchen").onclick=$("suchen").onclick=versuchen(async()=>{if(letzter.sucht)return;await rufen("/api/suchen","");await nachsehen();zaehlen=true});
$("netz").onchange=anderes;
$("netzsuche").onclick=netzesuchen;
const sehen=(haken,...felder)=>{$(haken).onchange=()=>{for(const f of felder)f.type=$(haken).checked?"text":"password"}};
sehen("login-sehen",$("login").passwort);sehen("sehen",$("schluessel"));sehen("zugang-sehen",$("zugang").neu,$("zugang").nochmal);sehen("oeffnen-sehen",$("oeffnen").passwort);
$("wlan").onsubmit=versuchen(async e=>{
  const f=e.target,wahl=$("netz").value,ssid=wahl==="a"?$("ssid").value:wahl.slice(1),passwort=$("schluessel").value;
  beanstanden(f,"");
  if(!ssid)return beanstanden(f,t.wlan_fehlt,wahl==="a"?$("ssid"):$("netz"));
  if(new TextEncoder().encode(ssid).length>32)return beanstanden(f,t.wlan_lang,$("ssid"));
  if(passwort&&passwort.length<8)return beanstanden(f,t.wlan_kurz,$("schluessel"));
  $("verbinden").disabled=true;
  try{await rufen("/api/wlan",JSON.stringify({ssid,passwort}))}
  catch(x){$("verbinden").disabled=false;return beanstanden(f,{400:t.wlan_kurz,409:mit(t.w_laeuft,{n:ssid})}[x.message]||t.fehlt)}
  /* Beim Wechsel ist die Bridge einige Sekunden nicht erreichbar. */
  gewollt=ssid;Object.assign(letzter.wlan,{probe:"laeuft",probeName:ssid});$("wlanlage").textContent=mit(t.w_laeuft,{n:ssid});$("wlanlage").style.color="";$("wlanlage").hidden=false;anspringen($("wlanlage"));
  await nachsehen();
});
$("zugang").onsubmit=versuchen(async e=>{
  const f=e.target;beanstanden(f,"");if(!f.neu.checkValidity())return beanstanden(f,t.passwort_ungueltig,f.neu);if(f.neu.value!==f.nochmal.value)return beanstanden(f,t.passwort_ungleich,f.nochmal);
  try{await rufen("/api/passwort",JSON.stringify({neu:f.neu.value}));danach=schluesselAus(f.neu.value);f.reset();$("zugang-sehen").onchange();startet();hinweisen(bleibt=letzter.gekoppelt?t.passwort_gespeichert:t.passwort_geaendert)}catch(x){beanstanden(f,warum(x,{400:t.passwort_ungueltig}))}
});
$("sichern").onclick=versuchen(async()=>{
  await ablegen(await rufen("/api/sichern",JSON.stringify({passwoerter:$("geheim").checked})),`${name}-${$("geheim").checked?t.datei_sicherung:t.datei_ohne}.json`);melden(t.gesichert,5);
});
async function ablegen(antwort,datei){
  const a=document.createElement("a");a.href=URL.createObjectURL(await antwort.blob());a.download=datei;a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),10000);
}
const ART="heatnexus-lon-sicherung";
let sicherung;
async function wiederherstellen(passwort){
  beanstanden($("oeffnen"),"");
  try{await rufen("/api/wiederherstellen",JSON.stringify({sicherung,passwort}))}
  catch(f){if(f.message==="403")beanstanden($("oeffnen"),t.oeffnen_falsch,$("oeffnen").querySelector("input"));else grund({400:t.zurueck_ungueltig})(f);return}
  const netz=sicherung.geheim&&sicherung.wlan?.name;schliessen();
  /* Danach gelten das WLAN und das Passwort aus der Datei; diese Seite erreicht die Bridge womöglich nicht mehr. */
  if(netz)abschliessen(t.zurueck_fertig,mit(t.zurueck_fertig_text,{n:netz}),[[t.v_adresse,"http://"+heimname(letzter)]]);else startet();
}
/* Das Passwort wird nur für eine Datei gebraucht, die Passwörter enthält. */
function schliessen(datei=""){
  const f=$("oeffnen");f.reset();$("oeffnen-sehen").onchange();beanstanden(f,"");f.querySelector("h3").textContent=datei;f.hidden=!datei;$("zurueck").hidden=!!datei;
}
$("oeffnen-ab").onclick=()=>{schliessen();$("zurueck").focus()};
$("zurueck").onclick=()=>$("sicherung").click();
$("sicherung").onchange=versuchen(async e=>{
  const d=e.target.files[0];if(!d)return;
  const inhalt=await d.text();e.target.value="";
  try{sicherung=JSON.parse(inhalt)}catch{sicherung=null}
  if(sicherung?.art!==ART)return melden(t.zurueck_ungueltig);
  /* Die Bridge löst beim Wiederherstellen keine Sperre. */
  const sendet=sicherung.sender===true&&!ein&&!zu&&!!letzter.board;$("oeffnen-sender").hidden=!sendet;
  if(sicherung.geheim){schliessen(d.name);$("oeffnen").passwort.focus()}
  else if(await fragen(t.zurueck_frage,t.zurueck_folge+(sendet?" "+t.zurueck_sender:""),t.zurueck))await wiederherstellen();
});
$("oeffnen").onsubmit=versuchen(e=>wiederherstellen(e.target.passwort.value));
/* Der Kopf der Datei nennt Programm und Fassung; die Prüfsumme prüft erst die Bridge. */
async function fassungLesen(datei){
  const b=new Uint8Array(await datei.slice(0,112).arrayBuffer()),wort=von=>new TextDecoder().decode(b.slice(von,von+32)).split("\0")[0];
  return b[0]===0xE9&&wort(80)==="heatnexus-lon"?wort(48):"";
}
$("firmware").onclick=()=>laedt||$("datei").click();
$("datei").onchange=versuchen(async e=>{
  const d=e.target.files[0];if(!d)return;
  const neu=await fassungLesen(d);e.target.value="";
  if(!neu)return melden(t.firmware_fremd);
  if(!await fragen(mit(t.firmware_frage,{a:$("wert-firmware").textContent,n:neu}),t.firmware_folge,t.firmware_taste))return;
  $("firmware").ariaDisabled=laedt=true;hinweisen(bleibt="");if(fertig)lage("akzent",t.firmware_lage,t.firmware_lage_text);
  try{
    /* Mit einem verbrauchten Zufallswert wiese die Bridge erst die ganze Datei ab. */
    await rufen("/api/stand");await hochladen("/api/firmware",d,p=>melden(mit(t.firmware_laedt,{p})));vorUpdate=platz;startet()}
  catch(f){melden(f.message==="409"?warum(f,{}):t["firmware_"+f.message]||t.fehlt)}
  finally{$("firmware").ariaDisabled=laedt=false}
});
function mehrZeigen(zeile){
  mehr=true;zeigen(letzter);
  (zeile?.querySelector("summary")||[...$("einstellungen").querySelectorAll("summary")].find(e=>e.offsetParent)).focus();
}
$("mehr").onclick=()=>mehrZeigen();
function boardZeigen(){$("zeile-board").open=true;mehrZeigen($("zeile-board"))}
$("heizung-board").querySelector("button").onclick=boardZeigen;
$("diagnose").onclick=versuchen(async()=>ablegen(await rufen("/api/diagnose"),name+"-diagnose.txt"));
$("neustart").onclick=versuchen(async()=>{await rufen("/api/neustart","");startet()});
/* Hier endet die Seite: Danach gelten ein anderes Passwort und oft ein anderes WLAN. */
function abschliessen(titel,text,zeilen){
  vorbei=true;melden("");
  for(const id of["einrichten","betrieb","einstellungen","mehr","werk","hinweis","adressen"])$(id).hidden=true;
  const e=$("abschluss"),h=e.querySelector("h2"),d=$("zugangsdaten");h.textContent=titel;e.querySelector("p").textContent=text;
  paare(d,zeilen.map(([n,x])=>["dt",n,"dd",x]),"div");
  for(const x of d.querySelectorAll("dd"))if(x.textContent.startsWith("http"))x.replaceChildren(verweis(x.textContent,x.textContent));
  e.hidden=false;scrollTo(0,0);anspringen(h);
}
$("werk").onclick=versuchen(async()=>{
  if(!await fragen(t.werk_frage,t.werk_folge,t.werk,true))return;
  const a=await(await rufen("/api/zuruecksetzen","")).json();
  abschliessen(t.werk_fertig,t.werk_fertig_text,[[t.wlan_name,a.wlan],[t.passwort,a.passwort],[t.v_adresse,a.adresse]]);
});
/* Die Suche unterbricht das WLAN kurz; im Betrieb erst, wenn jemand die Zeile öffnet. */
$("zeile-wlan").ontoggle=()=>{if($("zeile-wlan").open&&!$("netz").options.length)netzesuchen()};
const starten=()=>laufend().then(()=>{if(letzter&&!fertig&&!$("netz").options.length)netzesuchen()});
if(schluessel)starten();else abmelden();
