# Glossary

German terms used in the data and in this project. They are kept in German because the
English equivalents are not exact, and because they match the column names published by
the Berlin Fire Brigade.

| Term | Meaning |
|---|---|
| **AMPDS** | Advanced Medical Priority Dispatch System: the structured call-taking protocol used by Berlin's dispatch centre. Each call ends in a dispatch code such as `09E01` (chief complaint 09, determinant level E, subdivision 01). |
| **Ausrückzeit / Ausrückdauer** | Turnout time: from the alert at the station until the vehicle leaves. |
| **Bezirk** | One of Berlin's 12 boroughs/districts. |
| **Bezirksregion** | LOR level between Prognoseraum and Planungsraum (~140 areas). |
| **Bindungszeit** | Time a vehicle is committed to a mission (travel, on scene, transport, handover) until it is available again. |
| **Determinant level** | AMPDS urgency level of a dispatch code: Ω (Omega) < A < B < C < D < E (Echo). |
| **DLK** | Drehleiter mit Korb: aerial ladder truck. |
| **Eintreffzeit / Hilfsfrist** | Response time: from mission creation until the first vehicle arrives on scene. In the Berlin open data a flat 2 minutes for call-taking and dispatch is added. |
| **ELW** | Einsatzleitwagen: command vehicle. |
| **Einsatz** | Mission / incident. |
| **First Responder** | Units that can reach a patient before the ambulance (e.g. a fire engine crew), alerted for selected codes. |
| **KV / Ärztlicher Bereitschaftsdienst (116117)** | Kassenärztliche Vereinigung: the association of statutory health insurance physicians; it runs the out-of-hours medical service. Low-urgency 112 calls can be handed over to it (*KV-Abgabe*). |
| **LHF** | Lösch- und Hilfeleistungsfahrzeug: fire engine (fire and technical rescue). |
| **Leitstelle** | Dispatch centre (Berlin: integrated for fire and EMS, emergency number 112). |
| **LOR** | Lebensweltlich orientierte Räume: Berlin's official small-area geography. Three levels: Prognoseraum (~58), Bezirksregion (~140), Planungsraum (~540). Revised in 2021. |
| **NEF** | Notarzteinsatzfahrzeug: rapid-response car bringing an emergency physician to the scene (rendezvous system; the patient is transported by an RTW). |
| **Notarzt** | Emergency physician. |
| **Notfallkategorie (RD1–RD5)** | Berlin emergency category derived from the dispatch code. Introduced operationally on 25 March 2025; the open data report RD1–RD5 counts back to 2018, presumably mapped retroactively. It determines which resources are dispatched. Since then RD1/RD2 count as “critical”; RD5 is handed over to third parties (in practice the KV). |
| **Notfallreform** | Planned German federal reform of emergency care, including closer integration of 112 and the KV out-of-hours service (116117). |
| **Notverlegung** | Emergency inter-facility transfer. |
| **Planungsraum** | Smallest LOR level (~540 areas); the finest spatial unit in the open data. |
| **Prognoseraum** | Largest LOR level (~58 areas). |
| **RTW** | Rettungswagen: ambulance (paramedic crew). Variants in the data: RTW-C, RTW-B (different equipment/crew levels), RTW-BW (Bundeswehr), RTW-X. |
| **Sonderrechte / Sondersignal** | Driving with blue lights and siren. |
| **Vorhaltung** | Resource provision: how many vehicles are staffed where and when. |
| **Wache** | Fire/ambulance station. |
| **Zeitvorgabe / Erreichungsgrad** | Response-time target and the share of missions that meet it. Berlin's planning target for EMS: 10 minutes in 90 % of cases. |
