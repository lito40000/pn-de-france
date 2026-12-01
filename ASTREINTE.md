# Changement d'astreinte (PN de France › Sections › Planning)

Deux versions :

- `astreinte.html` (**active**) : sans connexion Microsoft. Demande par SMS/WhatsApp/mail avec motif ; après le OUI,
  l'appli indique les cases à modifier (agents D à N, ligne = 3 + jour de l'année) et ouvre le planning.
- `astreinte-sncf.html` (**en réserve**) : connectée au compte SNCF, lit et modifie le Planning 2027 toute seule
  (réglée sur : noms en ligne 3, colonnes D à N, dates en colonne C, onglet « planning 2027 », jaune FFFF00).
  Pour l'activer, après l'accord de la DSI : renseigner `CLIENT_ID` dans ce fichier, faire pointer le lien du menu
  de `index.html` vers `astreinte-sncf.html`, puis publier les deux pages avec `tools/publish_web.py`
  (mise à jour à distance, sans nouvelle APK).

Ci-dessous : la version connectée.

Module de l'appli Android pour demander un changement d'astreinte sur le **Planning 2027** (CAT Puyoo, Excel SharePoint SNCF).

## Ce que fait le module

1. **Connexion SNCF** : l'agent se connecte avec son e-mail SNCF (page Microsoft SNCF, compte Microsoft 365).
2. **Planning** : l'appli lit le fichier `planning 2027.xlsx` sur SharePoint et affiche la grille. Les cases **jaunes** sont les astreintes.
3. **Demande** : l'agent touche une de ses dates jaunes, choisit le collègue (son e-mail SNCF est retrouvé automatiquement), choisit *remplacement* ou *échange*, et écrit le **motif**.
4. **Notification du destinataire** : e-mail Outlook envoyé depuis le compte du demandeur, plus une notification Android (vérification toutes les 15 min, et à chaque ouverture).
5. **Validation** : si le destinataire accepte, l'appli **modifie directement le fichier Excel en ligne** : la couleur jaune (et la valeur de la case) passe de la case du demandeur à celle du destinataire. Le demandeur est prévenu par e-mail et notification.

Les demandes sont stockées dans `astreinte-demandes-2027.json`, créé automatiquement **dans le même dossier SharePoint** que le planning. Le fichier Excel lui-même n'est modifié qu'au moment d'une validation.

## À faire une seule fois : enregistrer l'appli chez Microsoft (Entra ID)

La connexion SNCF passe par Microsoft. L'appli doit avoir un *identifiant d'application* (client ID). À la SNCF, cette étape est en général faite ou autorisée par la **DSI** : transmettez-leur ces informations.

1. [portal.azure.com](https://portal.azure.com) › **Microsoft Entra ID** › **Inscriptions d'applications** › **Nouvelle inscription**
   - Nom : `PN de France – Astreinte`
   - Types de comptes : *Comptes dans cet annuaire d'organisation uniquement* (SNCF)
   - URI de redirection : plateforme **Client public/natif (mobile et bureau)**, valeur `pnfrance://auth`
2. **Authentification** › *Autoriser les flux de clients publics* : **Oui**
3. **Autorisations d'API** › Microsoft Graph › **Autorisations déléguées** :
   `User.Read`, `Files.ReadWrite.All`, `Mail.Send`, `People.Read`, `offline_access`, `openid`, `profile`, `email`
   — puis, si la SNCF l'exige, **Accorder le consentement administrateur**.
4. Copier l'**ID d'application (client)** et :
   - soit le mettre dans `app/src/main/assets/www/astreinte.html` (`const CLIENT_ID='…'`) puis pousser sur `main` → nouvelle APK ;
   - la page est ensuite mise à jour à distance (tools/publish_web.py), sans nouvelle APK.

Si l'annuaire SNCF n'est pas l'annuaire par défaut, remplacer `organizations` par l'ID du tenant SNCF dans `Auth.java` (`tenant`).

## Format attendu du planning

Une feuille avec les agents en lignes et les dates en colonnes (ou l'inverse, réglable). Les astreintes sont des cases à **remplissage jaune** (pas une mise en forme conditionnelle). L'onglet **Réglages** du module permet d'ajuster : feuille, ligne d'en-tête, colonne des noms, couleurs comptées comme astreinte. Ce réglage est partagé par toute l'équipe.

## Conditions

- Chaque agent doit avoir accès en **modification** au dossier SharePoint `CAT PUYOO`.
- Les règles d'accès conditionnel SNCF (appareil géré, MFA…) s'appliquent à la connexion.
