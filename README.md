# FamilyWall integration for Home Assistant — calendrier familial, agenda et listes

[Français](#français) · [English](#english)

Unofficial FamilyWall integration for Home Assistant with family calendar sync, shopping lists, to-do lists and an optional grouped agenda dashboard card.

Synchronisez les calendriers FamilyWall, les événements familiaux, les listes de courses et les tâches avec Home Assistant. La carte Lovelace facultative affiche les rendez-vous par personne avec des pastilles colorées.

[![Open the integration in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=rs77760&repository=ha-familywall&category=integration)

## Français

Intégration communautaire et non officielle pour les calendriers et listes FamilyWall. Elle utilise le service web de FamilyWall, avec synchronisation régulière toutes les cinq minutes.

## Installation

Version testée avec Home Assistant 2026.12.2. Copier `custom_components/familywall` dans le dossier `config/custom_components`, redémarrer puis ajouter **FamilyWall** depuis Paramètres → Appareils et services. Renseigner les identifiants FamilyWall d'un compte ayant accès à la famille. Un compte utilisant uniquement Google doit disposer d'identifiants FamilyWall compatibles avec ce mode de connexion.

## Fonctions

- Calendriers des membres et événements de famille.
- Listes de courses et tâches.
- Création, modification et suppression des événements via l'action `familywall.change_event`.
- Carte d'agenda facultative avec regroupement des événements, prénoms et pastilles de couleur.

### Carte d'agenda

Installer Home Calendar Card depuis le Marketplace. Copier `lovelace/familywall-grouped-agenda.js` dans `config/www/familywall/`, puis ajouter la ressource `/local/familywall/familywall-grouped-agenda.js` de type module JavaScript dans les ressources des tableaux de bord.

Exemple à adapter aux identifiants d'entités et couleurs de sa famille :

```yaml
type: custom:familywall-grouped-agenda-v2
days_to_show: 14
calendars:
  - entity: calendar.familywall_membre
    name: Prénom
    color: "#4285f4"
    icon: mdi:account
original:
  type: custom:home-calendar-card
  calendars:
    - entity: calendar.familywall_membre
      name: Prénom
      color: "#4285f4"
      icon: mdi:account
```

Le compte FamilyWall et les données de famille restent propres à chaque installation. Les identifiants ne figurent pas dans ce dépôt. Les changements effectués sont transmis au service FamilyWall.

API non officielle : des changements du service peuvent nécessiter une adaptation.

### Ajout depuis le Marketplace

Le lien ci-dessus ouvre la fiche du dépôt dans Home Assistant 2026.11 ou plus récent. Si le projet n’est pas encore présent, ajoutez-le en tant que dépôt personnalisé. La procédure d'installation manuelle reste disponible ci-dessus. Voir la [documentation Marketplace](https://www.home-assistant.io/integrations/marketplace/).

## English

### Features

- Synchronize FamilyWall calendars, family events, shopping lists and tasks.
- Create, edit and delete events via the `familywall.change_event` action.
- Optional Lovelace agenda card with grouped events, member names and color badges.
- Cloud polling every five minutes.

### Installation

Tested with Home Assistant 2026.12.2.

1. Copy `custom_components/familywall` to `config/custom_components/`.
2. Restart Home Assistant.
3. Open Settings → Devices & services → Add integration and select FamilyWall.
4. Sign in with a FamilyWall account that has access to the family. Accounts using Google sign-in exclusively need compatible FamilyWall credentials.

### Optional agenda card

Install Home Calendar Card from the Marketplace. Copy `lovelace/familywall-grouped-agenda.js` to `config/www/familywall/` and register `/local/familywall/familywall-grouped-agenda.js` as a JavaScript module in dashboard resources. Use the YAML example above and replace the sample calendar entity, name and color with your own.

Each installation uses its own account and family data. Changes are synchronized with the FamilyWall web service. This community integration uses an unofficial API, which may change; it is not affiliated with FamilyWall.

### Support

For a bug report, include the Home Assistant version, integration version and relevant redacted error messages. Never include your password, session token or personal calendar contents.

### Marketplace installation

The badge above opens this repository in Home Assistant 2026.11 or later. Add it as a custom repository if needed; manual installation remains available. See the [Marketplace documentation](https://www.home-assistant.io/integrations/marketplace/).

---

Les logos et marques appartiennent à leurs titulaires respectifs et servent à identifier les produits compatibles. / Logos and trademarks belong to their respective owners and identify compatible products.
