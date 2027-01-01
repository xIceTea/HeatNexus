/**
 * Texte der Karten, bevor das Wörterbuch vom Server da ist: Kartenauswahl, Fehler der Konfiguration, Laden.
 * Sie stehen in der Sprache des angemeldeten Nutzers; eine unbekannte liest Englisch.
 */
import { grundsprache } from "./teile/werte.js";

const KARTENTEXTE = {
  de: {
    leitwert: "Zustand und Kesseltemperatur groß, Nebenwerte klein.",
    kennwerte: "Werte im Raster; ein Tipp öffnet den Verlauf.",
    puffer: "Puffersäule mit Temperaturen oben, Mitte und unten.",
    schaubild: "Die Anlage als Schaubild, mit Werten und laufenden Pumpen.",
    schaubild_titel: "Anlagenschaubild",
    laedt: "Das Schaubild wird geladen.",
    ladefehler: "Das Schaubild konnte nicht geladen werden.",
    konfiguration: "Konfiguration fehlt",
    farbsatz: "Unbekannter Farbsatz: {wert}",
    helligkeit: "Unbekannte Helligkeit: {wert}",
    schrift: "Unbekanntes Schriftmaß: {wert}",
  },
  en: {
    leitwert: "Status and boiler temperature large, secondary values small.",
    kennwerte: "Values in a grid; tap one to open its history.",
    puffer: "Accumulator tank column with top, middle and bottom temperatures.",
    schaubild: "The system as a diagram, with values and running pumps.",
    schaubild_titel: "System diagram",
    laedt: "The diagram is loading.",
    ladefehler: "The diagram could not be loaded.",
    konfiguration: "Configuration missing",
    farbsatz: "Unknown colour set: {wert}",
    helligkeit: "Unknown brightness: {wert}",
    schrift: "Unknown font size: {wert}",
  },
  nl: {
    leitwert: "Status en keteltemperatuur groot, nevenwaarden klein.",
    kennwerte: "Waarden in een raster; een tik opent de geschiedenis.",
    puffer: "Buffervatkolom met temperaturen boven, midden en onder.",
    schaubild: "De installatie als schema, met waarden en draaiende pompen.",
    schaubild_titel: "Installatieschema",
    laedt: "Het schema wordt geladen.",
    ladefehler: "Het schema kon niet worden geladen.",
    konfiguration: "Configuratie ontbreekt",
    farbsatz: "Onbekende kleurenset: {wert}",
    helligkeit: "Onbekende helderheid: {wert}",
    schrift: "Onbekende lettergrootte: {wert}",
  },
};

/** Home Assistant trägt die Sprache des Nutzers am `<html>`-Element ein. */
export function kartentext(schluessel, wert = "") {
  const sprache = grundsprache((document.documentElement || {}).lang) || "de";
  return (KARTENTEXTE[sprache] || KARTENTEXTE.en)[schluessel].replace("{wert}", () => wert);
}
