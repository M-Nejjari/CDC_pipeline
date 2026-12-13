# Suivi des commandes par capture des changements

La boutique écrit dans PostgreSQL. Le tableau des ventes montre le dernier état répliqué. Pour établir pourquoi ces écrans peuvent diverger, la supervision lit les deux bases, interroge Connect et Kafka UI et affiche le journal NiFi.

~~~mermaid
flowchart LR
    B[Boutique 8501] --> S[(commandes)]
    S -->|WAL| D[postgres-commandes]
    D --> K[commerce.public.commandes]
    K --> J[postgres-sink-commandes]
    J --> C[(commandes_cible)]
    C -->|SELECT| V[Ventes 8502]
    K --> N[NiFi / nifi-commandes-tp]
    N --> A[Archives JSONL]
    K --> U[Kafka UI]
    U -->|Offsets| M[Supervision 8503]
    S -->|Lecture| M
    C -->|Lecture| M
    A -->|Lecture| M
    R[API Connect] -->|Tâches| M
~~~

| Cahier des charges | Projet conservé |
|---|---|
| ecommerce.public.orders | commandes.public.commandes |
| analytics.public.orders_current | commandes_cible.public.commandes sur postgres-sink |
| Topic ecommerce.public.orders | Topic commerce.public.commandes |
| orders-jdbc-sink | postgres-sink-commandes, groupe connect-postgres-sink-commandes |
| nifi-orders-audit | nifi-commandes-tp |
| order_id, NEW, PAID | id, EN_ATTENTE, PAYEE |
| 15 000 centimes | montant décimal 150.00 et devise MAD |

Seul le connecteur JDBC écrit dans la table cible avec le rôle sink_user. Le compte cdc_lecture de chaque instance dispose de SELECT. La migration ajoute devise, date_modification et cle_test sans réécrire les quatre lignes existantes. Les indicateurs comptent tous les statuts, mais additionnent seulement les montants PAYEE explicitement en MAD.

[Vérifier le fonctionnement](VERIFICATION.md) · [Résultats des tests](preuves/validation-finale.md) · [Checklist](CDC_AI_Checklist.md) · [Traces des deux cycles](preuves/demonstration.json)

## Lancement sous Windows

Docker Desktop en mode Linux avec Compose récent, PowerShell 7 et Python 3.11 ou plus récent accessible par python. Prévoir 8 Go disponibles pour Docker, les ports du tableau ci-dessous et Internet au premier téléchargement. Depuis PowerShell, ouvrir le dossier projet1. Chaque commande suivante s’exécute à sa racine.

**Poste déjà installé.** Conserver le nom de projet, le dossier data et le fichier .env associé aux volumes. Si les services sont arrêtés, les démarrer avant de lire leur état.

~~~powershell
Set-Location "$HOME\Desktop\kit-tp-cdc-commandes\projet1"
.\scripts\laboratoire.ps1 demarrer
.\scripts\laboratoire.ps1 etat
~~~

**Première installation sur un poste libre.** Décompresser l’archive puis entrer dans projet1. Ne pas lancer de seconde copie sur les ports ou conteneurs du poste original. Sur des volumes neufs sans .env, utiliser uniquement les commandes suivantes.

~~~powershell
.\scripts\laboratoire.ps1 installer
.\scripts\laboratoire.ps1 etat
~~~

Le lanceur génère huit secrets locaux à partir de .env.example, prépare le montage NiFi et les permissions du journal Kafka vierge, démarre les bases et le courtier, adapte la cible avant la source, configure Connect, importe le groupe NiFi et construit l’image des trois interfaces. Ne jamais recréer .env pour des volumes déjà utilisés. Le fichier compose.app.yaml complète compose.yaml. La commande etat doit afficher neuf services actifs et les deux couples connecteur / tâche RUNNING. Contrôler ensuite les données.

| Service | Accès |
|---|---|
| Boutique | http://127.0.0.1:8501 |
| Tableau des ventes | http://127.0.0.1:8502 |
| Supervision | http://127.0.0.1:8503 |
| PostgreSQL source | `127.0.0.1:5433` |
| PostgreSQL cible | `postgres-sink:5432` dans le réseau Compose |
| Kafka | `127.0.0.1:29092` sur Windows, `kafka:9092` dans Compose |
| Kafka Connect | http://127.0.0.1:8083 |
| Kafka UI | http://127.0.0.1:8080 |
| NiFi | https://localhost:8443/nifi/ |

## Vérification reproductible

1. Dans Boutique, créer une commande à 125 MAD. Relever son ID. Actualiser pour vérifier qu’elle reste unique. Rechercher le numéro dans Ventes et Supervision. Attendre la première réplication.
2. Dans Boutique, marquer la commande payée puis modifier le montant à 150. Attendre chaque état dans Ventes. Confirmer la suppression de cette seule commande de test. Filtrer le journal de supervision sur son ID. Il doit conserver l’historique. Les indicateurs de Ventes portent sur toute la cible même pendant une recherche.
3. Pour tester les lots, déplier Génération de lots. Le bouton de 100 crée un lot distinct. Le générateur périodique se limite à 100 commandes au plus et cinq minutes, avec arrêt manuel. L’arrêter avant la démonstration automatisée.
4. Dans un environnement calme, exécuter les deux contrôles suivants. Ils écrivent de vraies données synthétiques et suspendent brièvement le sink. Le premier laisse une commande témoin. Le second laisse deux lots de 100. Éviter les écritures concurrentes.

~~~powershell
.\scripts\laboratoire.ps1 test
.\scripts\laboratoire.ps1 demo -Attente 16
~~~

Le test doit terminer par PASS après création, paiement pendant la pause, reprise, correction du montant et suppression. Le scénario complet s’exécute deux fois avec de nouveaux ID. Saisir l’ID de reference dans les écrans. L’option Attente prolonge chaque pause de 16 secondes. Compter plusieurs minutes, notamment pour la validation des offsets. Une hausse du retard est attendue, sa valeur dépend du trafic et du moment du relevé. Attendre la comparaison des 101 lignes puis le retour à zéro. Lire le dernier fichier de preuves/runs, distinct des traces fournies.

~~~powershell
Get-ChildItem .\preuves\runs\demo-*.json | Sort-Object LastWriteTime -Descending | Select-Object -First 1 | Get-Content -Raw
~~~

## Arrêt et reprise

~~~powershell
.\scripts\laboratoire.ps1 arreter
.\scripts\laboratoire.ps1 demarrer
.\scripts\laboratoire.ps1 etat
~~~

L’arrêt conserve les conteneurs et les volumes. Ne pas effacer les volumes, les offsets ou le slot. En cas d’interruption pendant une pause, utiliser `.\scripts\laboratoire.ps1 reprendre`. Pour une tâche FAILED, consulter `docker compose logs --tail 80 connect`, les droits SQL et le schéma. Si Docker ne répond pas, démarrer Docker Desktop et contrôler `docker info`. Si un port est occupé, identifier d’abord le processus en conflit. Un retard inconnu reste indisponible. Contrôler Kafka UI et le nom du groupe. Après une panne cible, attendre la disponibilité de PostgreSQL, vérifier le sink puis la convergence SQL.

## Soutenance en trois minutes

**0:00 à 0:40.** Créer une commande et relever son numéro. « Nous voulons suivre l’état courant et conserver les changements, même après suppression. La boutique écrit une seule fois. PostgreSQL journalise la transaction et Debezium la publie dans Kafka. »

**0:40 à 1:25.** Ouvrir la capture pause2. « Pour isoler le rôle du consommateur JDBC, nous l’avons mis en pause après la création de la commande 222. La source indique Payée, la copie indique En attente. La tâche source fonctionne toujours. Le groupe du sink a validé 247 et le journal se termine à 348. La différence vaut 101 positions. »

**1:25 à 2:10.** Montrer attente2 puis payee2. « Le tableau commercial lit uniquement la cible. Après la reprise, le sink retrouve la même ligne par la clé id et applique le paiement sans nouvelle saisie. Les cent autres commandes arrivent aussi. Nous comparons identifiant, montant, devise et statut avant de conclure. »

**2:10 à 3:00.** Montrer filtre et le journal JSON. « Après suppression, la ligne disparaît des deux bases. NiFi garde création, paiement, suppression et marqueur nul. Son groupe a sa propre position de lecture. Deux cycles ont donné le même résultat. Ce test démontre le rattrapage local sur ce jeu de données. Il ne mesure ni le débit maximal ni la haute disponibilité. »

Pour tenir les trois minutes, s’appuyer sur les [captures](preuves/captures) et annoncer explicitement qu’elles proviennent de l’exécution enregistrée. Lancer le test complet avant la présentation.

## Import NiFi manuel de secours si le groupe TP CDC est absent

1. Ouvrir NiFi avec le compte `etudiant` et la valeur locale de `NIFI_PASSWORD`. Le certificat du laboratoire est auto-signé.
2. Sur le canevas racine, déposer un groupe de processus, choisir l’import depuis un fichier et sélectionner [nifi/commandes.json](nifi/commandes.json).
3. Dans les services contrôleurs du groupe, vérifier `Connexion Kafka TP` avec `kafka:9092` et `PLAINTEXT` puis activer le service. Vérifier le topic `commerce.public.commandes` et le groupe `nifi-commandes-tp`.
4. Démarrer les 12 processeurs du groupe. Contrôler les files et les bulletins. Lancer un seul exemplaire de ce groupe.
5. Ouvrir `data/nifi-output`. Chaque fichier `topic-partition-offset.jsonl` contient les métadonnées en première ligne puis les octets de la valeur Kafka. Une tombstone porte un indicateur vrai et aucune valeur. Un enregistrement rejeté peut contenir des octets invalides après la première ligne. Les anciens fichiers sans extension sont les exemples historiques du dépôt.

Le routage des tombstones précède l’analyse JSON. Les autres sorties sont `snapshot`, `insertion`, `mise-a-jour`, `suppression` et `rejets`. Les écritures en échec sont remises en file. Le nom déterministe empêche de créer un second fichier lors de la relecture du même offset.

## Reprise, erreurs et doublons

Le [connecteur JDBC](connectors/postgres-sink.json) utilise la clé Kafka `id` avec `primary.key.mode=record_key`. Le mode `upsert` met à jour la même ligne en cas de relecture et `delete.enabled=true` propage les suppressions. Cette configuration ne garantit pas une livraison exactement une fois.

Le schéma cible est géré par SQL (`schema.evolution=none`). Avec `errors.tolerance=none`, une erreur non traitée peut arrêter la tâche alors que le connecteur affiche encore `RUNNING`. Contrôler les deux états dans [le guide de vérification](VERIFICATION.md).

- Kafka Connect conserve les offsets du connecteur dans le topic `connect_offsets`. Debezium reprend la lecture du journal PostgreSQL depuis la position enregistrée après un redémarrage normal.
- Le slot de réplication PostgreSQL retient le WAL non encore consommé. Si le connecteur reste arrêté longtemps, le WAL peut grossir. Surveiller le slot et l'espace disque.
- Kafka conserve les événements selon la politique du topic. Un consommateur qui redémarre avec le même groupe reprend selon ses offsets. Un nouveau groupe peut relire les événements.
- Les événements peuvent être rejoués après une reprise ou une réinitialisation. Pour éviter les doublons métier, utiliser la clé primaire `id`, l'opération et/ou les métadonnées de source (LSN/transaction) pour dédupliquer côté destination.
- Dans NiFi, prévoir une relation d'échec/rejet, une pénalité ou file de reprise, et contrôler les bulletins des processeurs. Ne supprimer les données d'erreur qu'après diagnostic.


## Préparer une remise

Le dossier [exemples](preuves/exemples) contient quatre fichiers de test de la commande 222. Pour régénérer le kit et le guide, installer ReportLab sur le poste de préparation puis lancer `python .\docs\generer_tp_court.py`. Les sorties se trouvent dans le dossier voisin output/pdf. Vérifier les fichiers de preuves et les captures avant de les transmettre. L’archive de code exclut les volumes, .env, les sauvegardes et les journaux privés. L’importeur NiFi accepte le certificat autosigné local sans vérifier sa chaîne. Réserver ce réglage au laboratoire local.

## Sources techniques

- [Documentation Debezium 3.7 — connecteur PostgreSQL](https://debezium.io/documentation/reference/3.7/connectors/postgresql.html)
- [Documentation Apache Kafka — images Docker](https://kafka.apache.org/community/downloads/)
- [Documentation du processeur NiFi 2.12 ConsumeKafka](https://nifi.apache.org/components/org.apache.nifi.kafka.processors.ConsumeKafka/)
- [Documentation du processeur NiFi 2.12 EvaluateJsonPath](https://nifi.apache.org/components/org.apache.nifi.processors.standard.EvaluateJsonPath/)
- [Documentation du processeur NiFi 2.12 RouteOnAttribute](https://nifi.apache.org/components/org.apache.nifi.processors.standard.RouteOnAttribute/)
- [Image officielle Apache NiFi](https://hub.docker.com/r/apache/nifi)
