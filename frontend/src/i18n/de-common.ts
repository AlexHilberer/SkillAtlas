/** German texts of format.ts and the names that come from the data. The English text is the key. */
export const DE_COMMON: Record<string, string> = {
  // Languages
  German: 'Deutsch', English: 'Englisch', French: 'Französisch', Luxembourgish: 'Luxemburgisch', Dutch: 'Niederländisch', Italian: 'Italienisch',
  Spanish: 'Spanisch', Polish: 'Polnisch', Portuguese: 'Portugiesisch',
  ' or ': ' oder ', '{language} only': 'nur {language}', 'Not stated': 'Keine Angabe',
  // Levels, degrees, job types, work models, contracts
  Intern: 'Praktikum', Junior: 'Junior', 'Mid-level': 'Mittel', Senior: 'Senior', Lead: 'Lead',
  'Vocational training': 'Ausbildung', Bachelor: 'Bachelor', Master: 'Master', PhD: 'Promotion',
  'Data engineering': 'Data Engineering', 'AI and ML': 'KI und ML', 'BI and analysis': 'BI und Analyse', 'Data management': 'Datenmanagement',
  'Cloud and IT operations': 'Cloud und IT-Betrieb', Software: 'Software', 'Other engineering': 'Anderes Engineering',
  'Consulting and management': 'Beratung und Management', Other: 'Sonstige',
  Remote: 'Remote', Hybrid: 'Hybrid', 'On-site': 'Vor Ort',
  Permanent: 'Unbefristet', Temporary: 'Befristet', Freelance: 'Freiberuflich', Internship: 'Praktikum', 'Working student': 'Werkstudent',
  Apprenticeship: 'Ausbildung', 'Full-time': 'Vollzeit', 'Part-time': 'Teilzeit', 'Full or part-time': 'Voll- oder Teilzeit',
  // Skill categories and kinds
  'Cloud and data platforms': 'Cloud- und Datenplattformen', 'Storage and databases': 'Speicher und Datenbanken', 'ML and AI': 'ML und KI',
  'DevOps and infrastructure': 'DevOps und Infrastruktur', 'Programming languages': 'Programmiersprachen',
  Technical: 'Fachlich', 'Tool or platform': 'Tool oder Plattform', Method: 'Methode', 'General skill': 'Allgemeine Fähigkeit',
  // Industries, as stored
  'Industry not set': 'Branche nicht gesetzt', 'IT & Software': 'IT & Software', Consulting: 'Beratung', Staffing: 'Personaldienstleistung',
  'Finance & Banking': 'Finanzen & Banken', Insurance: 'Versicherungen', Automotive: 'Automobil',
  'Manufacturing & Engineering': 'Industrie & Maschinenbau', 'Energy & Utilities': 'Energie & Versorgung',
  'Healthcare & Pharma': 'Gesundheit & Pharma', 'Public Sector': 'Öffentlicher Sektor', 'Research & Academia': 'Forschung & Hochschulen',
  Telecommunications: 'Telekommunikation', 'Retail & E-Commerce': 'Handel & E-Commerce', 'Transport & Logistics': 'Transport & Logistik',
  'Media & Marketing': 'Medien & Marketing', 'Construction & Real Estate': 'Bau & Immobilien', Legal: 'Recht', Space: 'Raumfahrt',
  // Countries, as stored
  Germany: 'Deutschland', Luxembourg: 'Luxemburg', France: 'Frankreich', Belgium: 'Belgien',
  // Fit
  Qualified: 'Qualifiziert', Stretch: 'Knapp', 'Not yet': 'Noch nicht', Unclear: 'Unklar',
  'You have at least 60% of the required skills and meet the language, experience and degree requirements':
    'Du hast mindestens 60 % der geforderten Skills und erfüllst Sprache, Erfahrung und Abschluss',
  'You have at least 40% of the required skills and at most one gap, over 90% if a language is missing': 'Du hast mindestens 40 % der geforderten Skills und höchstens eine Lücke, über 90 %, wenn eine Sprache fehlt',
  'Too many required skills or conditions are missing': 'Zu viele geforderte Skills oder Bedingungen fehlen',
  'The ad has no text yet, so it cannot be judged': 'Die Anzeige hat noch keinen Text und lässt sich nicht beurteilen',
  Overqualified: 'Überqualifiziert', 'Needs {n}+ years': 'Braucht {n}+ Jahre',
  '{n}+ years of experience': '{n}+ Jahre Erfahrung', '{degree} degree': 'Abschluss {degree}',
  // Numbers and sentences
  '<1%': '<1\u00a0%', '{p}%': '{p}\u00a0%', '{n} more': '{n} weitere',
  'You have {have} of the {all} skills.': 'Du hast {have} der {all} Skills.', 'You have the one skill it asks for.': 'Du hast den einen Skill, den sie fordert.',
  'You have all {all} skills.': 'Du hast alle {all} Skills.', 'Missing: {names}.': 'Es fehlt: {names}.', 'It also asks for {gaps}.': 'Außerdem gefordert: {gaps}.',
  'Town not stated': 'Ort nicht angegeben',
  // Plurals used with plural()
  '{n} job': '{n} Job', '{n} jobs': '{n} Jobs', '{n} ad': '{n} Anzeige', '{n} ads': '{n} Anzeigen',
  '{n} new job': '{n} neuer Job', '{n} new jobs': '{n} neue Jobs', '{n} year': '{n} Jahr', '{n} years': '{n} Jahre',
}
