"""Invented postings in the structure the job boards deliver. Company names are fictional."""

GERMAN = """Die Muster Daten GmbH ist seit 20 Jahren der Partner mit viel Erfahrung. Wir setzen auf SAP.

#### **Deine Aufgaben**

* Entwicklung und Betrieb von ETL-Strecken mit Azure Data Factory und Databricks
* Modellierung nach Data Vault 2.0

#### **Das bringst du mit**

* Abgeschlossenes Studium der Informatik oder eine Ausbildung zum Fachinformatiker
* Mindestens 3 Jahre Erfahrung mit Python und SQL
* Kenntnisse in Go oder Rust von Vorteil
* Verhandlungssicheres Deutsch und gutes Englisch, Französisch ist ein Pluspunkt

Idealerweise kennst du auch:

* Terraform
* Kubernetes

#### **Wir bieten**

* Hybrides Arbeiten, unbefristete Festanstellung in Vollzeit oder Teilzeit
* Jahresgehalt von 65.000 € bis 80.000 € brutto
* Sprachkurse in Spanisch und ein Tableau mit Obst
"""

ENGLISH = """**ABOUT THE ROLE**

You will operate our platform and go to market with the R&D team.

**What you will do**

* Run Kubernetes clusters on AWS
* Build CI/CD pipelines with GitLab CI

**Your profile**

* 5+ years of experience in DevOps
* Strong knowledge of Terraform, Go and Python
* Experience with Ansible is a plus
* Fluent English; French or German is required. Luxembourgish is considered an asset
* You excel in fast environments and react to incidents in a safe way

**What we offer**

* Fully remote work and a permanent contract
"""

FRENCH = """**Vos missions**

* Développer des pipelines de données avec Apache Spark et Airflow

**Votre profil**

* Diplôme Bac+5 en informatique
* Vous avez au moins 4 ans d'expérience avec Snowflake
* La connaissance de dbt est un atout
* Français courant, anglais B2, l'allemand est un atout

**Nous offrons**

* Un CDI à Luxembourg avec deux jours de télétravail, vous êtes dans une équipe pour les données et les outils
"""


def payload(n=1, site='indeed', **kw):
    return {'id': f'{site}-{n}', 'job_url': f'https://example.org/{site}/{n}', 'title': 'Data Engineer (m/w/d)',
            'company': 'Muster Daten GmbH', 'location': 'Saarbrücken, SL, Germany', 'description': GERMAN,
            'job_type': 'fulltime', **kw}
