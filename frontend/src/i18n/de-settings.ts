/** German texts of settings/. The English text is the key. */
export const DE_SETTINGS: Record<string, string> = {
  // SettingsDrawer
  'My profile': 'Mein Profil', Companies: 'Firmen', Searches: 'Suchen', Review: 'Prüfen',
  // Companies
  'set by you': 'von dir gesetzt', 'guessed by the model': 'vom Modell geschätzt', 'from the job board': 'von der Jobbörse', 'from the company name': 'aus dem Firmennamen',
  'Open a company to correct or complete its details.': 'Öffne eine Firma, um ihre Angaben zu korrigieren oder zu ergänzen.',
  Name: 'Name', 'Not set': 'Nicht gesetzt', Cities: 'Orte', Size: 'Größe', Jobs: 'Jobs', 'No company matches.': 'Keine Firma passt.',
  '← All companies': '← Alle Firmen', About: 'Über die Firma', 'The job boards gave no description.': 'Die Jobbörsen lieferten keine Beschreibung.',
  'Revenue: ': 'Umsatz: ', 'Skills it asks for': 'Gefragte Skills', 'None found yet.': 'Noch keine gefunden.', Website: 'Website', Address: 'Adresse',
  'Your details': 'Deine Angaben',
  'They take priority and are never overwritten. Leave a field empty to use the scraped value.':
    'Sie haben Vorrang und werden nie überschrieben. Lass ein Feld leer, um den gesammelten Wert zu nutzen.',
  'Scraped: {value}': 'Gesammelt: {value}', none: 'keine', 'Not known': 'Nicht bekannt', Notes: 'Notizen', Save: 'Speichern', Saved: 'Gespeichert',
  'Same company under another name?': 'Dieselbe Firma unter anderem Namen?', 'Known spellings: {names}': 'Bekannte Schreibweisen: {names}',
  'Merge into': 'Zusammenführen mit', 'Choose a company': 'Firma wählen',
  'Move all jobs of {from} to {to}? This cannot be undone.': 'Alle Jobs von {from} zu {to} verschieben? Das lässt sich nicht rückgängig machen.',
  Merge: 'Zusammenführen',
  // Profile
  'My skills ({n})': 'Meine Skills ({n})', 'The number shows how many collected jobs name the skill': 'Die Zahl zeigt, wie viele gesammelte Jobs den Skill nennen',
  'Add a skill': 'Skill hinzufügen', 'For example Terraform': 'Zum Beispiel Terraform', 'Not in the list? Choose a type': 'Nicht in der Liste? Wähle einen Typ',
  'Add “{name}” as a new skill': '„{name}“ als neuen Skill hinzufügen', 'Remove {name}': '{name} entfernen',
  'Add your first skill above, or import your resume with the command in the README.': 'Füge oben deinen ersten Skill hinzu oder importiere deinen Lebenslauf mit dem Befehl aus der README.',
  'Skill matches are up to date. The content similarity, and new skills in older postings, follow with the next daily run.':
    'Die Skill-Treffer sind aktuell. Die inhaltliche Ähnlichkeit und neue Skills in älteren Anzeigen folgen mit dem nächsten täglichen Lauf.',
  'Languages, experience and degree': 'Sprachen, Erfahrung und Abschluss',
  'A job with an unmet requirement is never marked as qualified': 'Ein Job mit einer unerfüllten Anforderung gilt nie als qualifiziert',
  None: 'Keine',
  'B2 is good working knowledge, C1 is fluent, C2 is native. Postings that ask for “fluent” count as C1.':
    'B2 sind gute Arbeitskenntnisse, C1 ist fließend, C2 ist Muttersprache. Anzeigen, die „fließend“ verlangen, zählen als C1.',
  'Years of experience': 'Jahre Erfahrung', 'Highest degree': 'Höchster Abschluss', 'What you have worked on': 'Woran du gearbeitet hast',
  'Sent to your Foundry model to compare it with job descriptions. Leave out personal details.':
    'Wird an dein Foundry-Modell gesendet, um es mit Jobbeschreibungen zu vergleichen. Lass persönliche Angaben weg.',
  // Review
  'New terms to decide': 'Neue Begriffe zum Entscheiden',
  'Accepted skills are searched in all stored postings with the next daily run': 'Akzeptierte Skills werden beim nächsten täglichen Lauf in allen gespeicherten Anzeigen gesucht',
  'Nothing to decide.': 'Nichts zu entscheiden.', 'Possible duplicates': 'Mögliche Duplikate',
  'These ads are similar, but not similar enough to merge automatically': 'Diese Anzeigen sind ähnlich, aber nicht ähnlich genug, um sie automatisch zusammenzuführen',
  'No open cases.': 'Keine offenen Fälle.', 'Learned skills': 'Gelernte Skills',
  'Added automatically or by you. Undo removes the term and its matches.': 'Automatisch oder von dir hinzugefügt. Rückgängig entfernt den Begriff und seine Treffer.',
  'Nothing learned yet.': 'Noch nichts gelernt.', 'Ignored terms ({n})': 'Ignorierte Begriffe ({n})',
  Term: 'Begriff', 'Skill name': 'Skill-Name', 'model, {p}% sure': 'Modell, {p} % sicher', 'decided by you': 'von dir entschieden',
  'Skill name for {term}': 'Skill-Name für {term}', 'Type of {term}': 'Typ von {term}', Accept: 'Akzeptieren', Ignore: 'Ignorieren',
  ', in {language}': ', auf {language}', '{p}% same wording': '{p} % gleicher Wortlaut', ', {p}% same meaning': ', {p} % gleiche Bedeutung',
  'Same job': 'Gleicher Job', 'Different jobs': 'Verschiedene Jobs',
  // Searches
  Netherlands: 'Niederlande', Austria: 'Österreich', Switzerland: 'Schweiz',
  'Searches per run: {counts}. A job board searches an active term at an active place if both selected it.':
    'Suchen pro Lauf: {counts}. Eine Jobbörse sucht einen aktiven Begriff an einem aktiven Ort, wenn beide sie ausgewählt haben.',
  'Search terms': 'Suchbegriffe', 'Used to find ads and to filter. New terms start with the next run.': 'Dienen zum Finden von Anzeigen und zum Filtern. Neue Begriffe starten mit dem nächsten Lauf.',
  'New search term': 'Neuer Suchbegriff', 'For example Cloud Architect': 'Zum Beispiel Cloud Architect', Add: 'Hinzufügen', Places: 'Orte',
  'LinkedIn: {linkedin}. Indeed and Glassdoor: {indeed}, {km} km': 'LinkedIn: {linkedin}. Indeed und Glassdoor: {indeed}, {km} km',
  'whole country': 'ganzes Land', 'Place on LinkedIn': 'Ort auf LinkedIn', 'Country on Indeed and Glassdoor': 'Land auf Indeed und Glassdoor',
  'Town on Indeed and Glassdoor (empty: whole country)': 'Ort auf Indeed und Glassdoor (leer: ganzes Land)', 'Radius in km': 'Radius in km', 'Add place': 'Ort hinzufügen',
  'Last run': 'Letzter Lauf', '{tokens} tokens used so far, database {size}': 'Bisher {tokens} Tokens verbraucht, Datenbank {size}',
  'No finished run yet.': 'Noch kein abgeschlossener Lauf.', 'The run was stopped before it finished.': 'Der Lauf wurde vor dem Ende abgebrochen.',
  'No problems.': 'Keine Probleme.', '{site}: {n} of {total} searches were incomplete': '{site}: {n} von {total} Suchen waren unvollständig',
  'The next run covers the same period again.': 'Der nächste Lauf deckt denselben Zeitraum erneut ab.',
  'Delete {name}': '{name} löschen', 'Delete the search “{name}”? Collected jobs stay.': 'Die Suche „{name}“ löschen? Gesammelte Jobs bleiben.',
  'Hidden as outside the field ({n})': 'Als fachfremd ausgeblendet ({n})', 'Show again': 'Wieder zeigen', 'Nothing hidden.': 'Nichts ausgeblendet.',
  'The model judged these job titles to be outside IT. Their jobs count nowhere.': 'Das Modell hat diese Jobtitel als fachfremd eingestuft. Ihre Jobs zählen nirgends.',
  'Maybe outside IT': 'Vielleicht fachfremd', 'The model was unsure. These jobs still count until you decide.': 'Das Modell war unsicher. Diese Jobs zählen weiter, bis du entscheidest.',
  'Level suggestions': 'Level-Vorschläge', 'The model was unsure about the level of these jobs.': 'Beim Level dieser Jobs war das Modell unsicher.',
  'by rule': 'per Regel', Hide: 'Ausblenden', Keep: 'Behalten', 'maybe {level}': 'vielleicht {level}',
}
