# Import CSV des listes de diffusion

Le fichier doit être encodé en UTF-8, comporter une ligne d’en-tête et utiliser des virgules ou des points-virgules comme séparateurs. Associez la colonne contenant les adresses e-mail, puis, si elles sont disponibles, celles du prénom, du nom, du statut d’inscription, de la date et de l’origine du consentement. L’aperçu indique les colonnes ignorées.

Si aucune colonne de statut n’est associée, une confirmation explicite est demandée : l’import ne peut alors pas identifier les désinscriptions présentes dans le fichier.

Les valeurs de statut suivantes sont reconnues, sans distinction entre majuscules et minuscules :

- Inscrit : `subscribed`, `inscrit`, `inscrite`, `active`, `actif`, `1`, `yes`, `oui`.
- Désinscrit : `unsubscribed`, `désinscrit`, `désinscrite`, `desinscrit`, `desinscrite`, `inactive`, `inactif`, `0`, `no`, `non`.

Une valeur inconnue ou vide dans une colonne de statut associée doit être corrigée. Lorsque le statut est associé, les adresses répétées sont signalées pour correction ; une désinscription explicite est toutefois enregistrée.

Une adresse valide explicitement désinscrite crée une opposition durable pour cette liste uniquement. L’import et la synchronisation ne lèvent pas les oppositions existantes. Les dates de consentement utilisent le format `AAAA-MM-JJ`. Une date invalide est signalée et n’est pas enregistrée, mais elle n’empêche pas l’enregistrement d’une désinscription explicite.

Le prénom, le nom, la date et l’origine du consentement sont enregistrés sur le membre de la liste, sans création de Contact. Les valeurs existantes non vides sont conservées et les différences sont signalées. La base légale par défaut de la liste reste distincte des informations de consentement importées : elle ne constitue pas une preuve de consentement individuel.
