# FamilyWall pour Home Assistant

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
