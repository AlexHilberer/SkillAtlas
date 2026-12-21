/** German texts of components/. The English text is the key. */
export const DE_COMPONENTS: Record<string, string> = {
  // Bars
  'None found in these jobs.': 'In diesen Jobs nichts gefunden.',
  '{name}: {jobs} of {total} jobs': '{name}: {jobs} von {total} Jobs', ', required in {n}': ', gefordert in {n}', ', in your profile': ', in deinem Profil',
  '. Without the selection: {share}': '. Ohne Auswahl: {share}',
  required: 'gefordert', 'optional or only mentioned': 'optional oder nur erwähnt', 'in your profile': 'in deinem Profil', 'not in your profile': 'nicht in deinem Profil',
  // Drawer, Layout, SettingsDrawer
  Close: 'Schließen', Main: 'Hauptnavigation', Overview: 'Übersicht', 'Deep dive': 'Analyse', Language: 'Sprache',
  Settings: 'Einstellungen', 'Settings, {n} to review': 'Einstellungen, {n} zu prüfen', 'Profile, companies, searches and review': 'Profil, Firmen, Suchen und Prüfen',
  'Log out': 'Abmelden',
  // FilterBar
  '7 days': '7 Tage', '30 days': '30 Tage', '90 days': '90 Tage', '1 year': '1 Jahr', '10 years': '10 Jahre', '{n} days': '{n} Tage',
  'Searches': 'Suchen', 'Show the terms of {group}': 'Begriffe von {group} zeigen', 'All searches': 'Alle Suchen', 'Place and term of the search that found the job': 'Ort und Begriff der Suche, die den Job gefunden hat',
  Industry: 'Branche', 'All industries': 'Alle Branchen', Source: 'Quelle', 'All sources': 'Alle Quellen', Place: 'Ort', 'All places': 'Alle Orte',
  Languages: 'Sprachen', 'All languages': 'Alle Sprachen',
  'Hides jobs that need a language you did not tick. The language of the ad counts as B2.':
    'Blendet Jobs aus, die eine Sprache verlangen, die du nicht angehakt hast. Die Sprache der Anzeige zählt als B2.',
  Skills: 'Skills', 'All skills': 'Alle Skills', 'Jobs that name at least one of them': 'Jobs, die mindestens einen davon nennen',
  'Not recorded': 'Nicht erfasst', '{label}: {n} chosen': '{label}: {n} ausgewählt', Filters: 'Filter', 'Posted in the last': 'Veröffentlicht in den letzten',
  Level: 'Level', Work: 'Arbeitsmodell', 'Skills and more': 'Skills und mehr', 'Show jobs': 'Jobs anzeigen', 'Active filters': 'Aktive Filter',
  'Remove filter {name}': 'Filter {name} entfernen', Reset: 'Zurücksetzen',
  // JobPanel
  'Job details': 'Jobdetails', Experience: 'Erfahrung', '{from}–{to} years': '{from}–{to} Jahre', '{n}+ years': '{n}+ Jahre',
  Degree: 'Abschluss', '{degree} or higher': '{degree} oder höher', Contract: 'Vertrag', 'Written in': 'Verfasst auf', Unknown: 'Unbekannt',
  'Company not named': 'Firma nicht genannt', 'Posted {date}': 'Veröffentlicht am {date}', Inactive: 'Inaktiv',
  'Open on {site}': 'Auf {site} öffnen', ', ad {n}': ', Anzeige {n}', Undo: 'Rückgängig',
  'Removes the job from your recommendations. It stays in the statistics.': 'Entfernt den Job aus deinen Empfehlungen. In der Statistik bleibt er.',
  'Mark as inactive': 'Als inaktiv markieren', 'Not interested': 'Nicht interessant', 'Interested again': 'Wieder interessant',
  'Never recommended again. The job stays in the statistics and in the list.': 'Wird nie wieder empfohlen. In der Statistik und in der Liste bleibt der Job.', 'Not met: {gaps}': 'Nicht erfüllt: {gaps}',
  'Languages, experience and degree fit.': 'Sprachen, Erfahrung und Abschluss passen.',
  'Overqualified: the level is below your experience, so the score is lower.': 'Überqualifiziert: Das Level liegt unter deiner Erfahrung, daher ist der Score niedriger.',
  Required: 'Gefordert', Mentioned: 'Erwähnt', Optional: 'Optional', 'Add to my profile': 'Zu meinem Profil hinzufügen',
  'You have one of the missing skills? Select it to add it to your profile.': 'Du hast einen der fehlenden Skills? Wähle ihn aus, um ihn deinem Profil hinzuzufügen.',
  'Typical tasks': 'Typische Aufgaben', 'Full description': 'Vollständige Beschreibung',
  'No description is stored. LinkedIn sometimes blocks it. Use the link to the original ad.':
    'Es ist keine Beschreibung gespeichert. LinkedIn blockiert sie manchmal. Nutze den Link zur Originalanzeige.',
  'Found as {ads}': 'Gefunden als {ads}', 'Counted as one job. Separate an ad if it is a different job.': 'Als ein Job gezählt. Trenne eine Anzeige, wenn sie ein anderer Job ist.',
  '{site}, first seen {date}': '{site}, zuerst gesehen am {date}', Separate: 'Trennen',
  // JobTable
  Fit: 'Passung', Score: 'Score', Posted: 'Veröffentlicht', Job: 'Job', Company: 'Firma', 'Sort by {label}': 'Nach {label} sortieren', 'Sort by': 'Sortieren nach',
  'All jobs': 'Alle Jobs', 'Open a job to read it, mark it as inactive or go to the original ad': 'Öffne einen Job, um ihn zu lesen, als inaktiv zu markieren oder zur Originalanzeige zu gehen',
  'Title or company': 'Titel oder Firma', 'Press Enter to search': 'Enter drücken zum Suchen', 'No job matches.': 'Kein Job passt.',
  Previous: 'Zurück', Next: 'Weiter', '{from}–{to} of {total}': '{from}–{to} von {total}',
  // MultiSelect
  '{n} of {total}': '{n} von {total}', Search: 'Suchen', 'Search {label}': '{label} durchsuchen', 'Select all found': 'Alle gefundenen auswählen',
  'Select all': 'Alle auswählen', 'Nothing found': 'Nichts gefunden',
  // Score
  'No fit score': 'Kein Score', 'Fit score {score} of 100': 'Score {score} von 100',
  'Fit score: 70% skills, 30% similarity of content': 'Score: 70 % Skills, 30 % inhaltliche Ähnlichkeit',
  // SelectionBar
  Needs: 'Braucht', Type: 'Typ', ' of {jobs}': ' von {jobs}',
  'Click anything in the charts to see only those jobs. Combine as many as you like, on every tab.':
    'Klicke etwas in den Diagrammen an, um nur diese Jobs zu sehen. Kombiniere beliebig viel, auf jedem Tab.',
  'Remove {name} from the selection': '{name} aus der Auswahl entfernen', '{n} selected': '{n} ausgewählt',
  'Moves it to the filters at the top, which are remembered': 'Verschiebt sie in die Filter oben, die gespeichert werden',
  'Keep as filter': 'Als Filter behalten', Clear: 'Leeren', 'A small sample, so read shares with care.': 'Eine kleine Stichprobe, lies die Anteile mit Vorsicht.',
  'No job fits this combination. Remove one part of it or choose a longer period.': 'Kein Job passt zu dieser Kombination. Entferne einen Teil oder wähle einen längeren Zeitraum.',
  // ui
  'Could not load the data: {message}': 'Die Daten konnten nicht geladen werden: {message}', 'Try again': 'Erneut versuchen', Loading: 'Lädt',
  'None required': 'Keine gefordert', All: 'Alle',
  Certifications: 'Zertifikate', Regrade: 'Neu auswerten', 'Regrading…': 'Wird ausgewertet…',
  'Reads the ad again: rules, then the model. Values you set stay.': 'Liest die Anzeige erneut: Regeln, dann das Modell. Von dir gesetzte Werte bleiben.',
  'Regraded with the rules and the model.': 'Mit Regeln und Modell neu ausgewertet.', 'Model not configured: regraded with the rules only.': 'Kein Modell eingerichtet: nur mit Regeln neu ausgewertet.', Classification: 'Zuordnung', 'Industry of {company}': 'Branche von {company}', Automatic: 'Automatisch',
  'Level set by you. ': 'Level von dir gesetzt. ', 'Level found {how}. ': 'Level {how} erkannt. ',
  'in the title': 'im Titel', 'from the years of experience': 'an den Berufsjahren', 'in the text': 'im Text', 'by the language model': 'vom Sprachmodell',
  'Your choice wins over the automatic one and stays after the next run. The industry applies to all jobs of the company.':
    'Deine Wahl gilt vor der automatischen und bleibt nach dem nächsten Lauf. Die Branche gilt für alle Jobs der Firma.',
}
