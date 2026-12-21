# Ricettario MagmaBase (Django)

Versione Django e Bootstrap del sito PHP MagmaBase: ricerca di libri, ricette e regioni (con filtri libro per ricetta, intervallo di anni e numero minimo/massimo di pagine e ricette); dettagli correlati in tabelle ordinabili e paginati 15 alla volta per le ricette e 10 per gli altri; creazione e modifica delle ricette con associazione a una o più regioni; eliminazione delle ricette non verificate.

Nei dettagli, ricette, libri e regioni collegati sono navigabili con link reciproci.

## Avvio locale con PostgreSQL

1. Avvia il servizio PostgreSQL.
2. Crea e attiva un ambiente virtuale Python.
3. Installa le dipendenze: `python -m pip install -r requirements.txt`
4. Imposta i parametri di connessione nella sessione PowerShell:

   ```powershell
   $env:POSTGRES_DB = "my_magmabase"
   $env:POSTGRES_USER = "postgres"
   $env:POSTGRES_HOST = "127.0.0.1"
   $env:POSTGRES_PORT = "5432"
   $env:POSTGRES_PASSWORD = "..."
   ```

   Non salvare la password nel codice o in file versionati.
5. Crea lo schema e importa i dati del foglio ODS fornito:

   ```powershell
   python manage.py migrate
   python manage.py import_ods
   ```

6. Avvia il sito: `python manage.py runserver`
7. Apri `http://127.0.0.1:8000/`.

Il database predefinito si chiama `my_magmabase`; le credenziali sono configurabili con `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST` e `POSTGRES_PORT`. Il comando `import_ods` importa libri, pagine, ricette, ingredienti, regioni e le relative associazioni da `ricettario/migrations/db_clean.ods`. Per evitare perdite di dati, interrompe l'importazione se una delle tabelle di destinazione contiene già record.

Per amministrare libri, regioni, ingredienti, pubblicazioni e lo stato di verifica delle ricette, crea un utente amministratore con `python manage.py createsuperuser` e visita `/admin/`.

Bootstrap 5.3 viene caricato dalla CDN jsDelivr; per l'aspetto completo dell'interfaccia è necessaria una connessione internet.

Per un sito production ready, impostare `DJANGO_SECRET_KEY` e `DJANGO_ALLOWED_HOSTS` e configura `DJANGO_DEBUG=0`.

## Verifica

Esegui i test con `python manage.py test`.