# AnimGen — Générateur de vidéos gratuit

Application web **100 % locale et gratuite** qui génère des animations vidéo en MP4 (H.264), sans compte, sans limite et sans envoyer aucune donnée sur Internet.

## Musique d'ambiance

Chaque vidéo peut être générée avec une **musique d'ambiance synthétisée localement** (aucun fichier audio externe, libre de droits) :

| Ambiance | Description |
|---|---|
| Calme | Nappes douces + carillons cristallins |
| Rêveur | Accords maj7 flottants avec modulation lente |
| Mystique | Drone grave, harmoniques suspendues |
| Énergique | Arpèges rapides + pulsation rythmique |

L'audio est synthétisé en temps réel (numpy) puis encodé en AAC et multiplexé dans le MP4 avec le ffmpeg embarqué.

## Styles d'animation disponibles

| Style | Description |
|---|---|
| Plasma organique | Dégradés fluides psychédéliques |
| Vagues d'interférence | Ondes radiales qui se croisent |
| Tunnel hypnotique | Anneaux attirant vers le centre |
| Spirale galactique | Spirales de couleurs en rotation |
| Rayons de lumière | Faisceaux rotatifs émanant du centre |
| Nébuleuse cosmique | Nuages fractals animés + ciel étoilé |
| Mosaïque hexagonale | Ruche d'hexagones ondulant en vagues |
| Étoiles filantes | Ciel nocturne avec traînées lumineuses |
| Particules lumineuses | Points lumineux orbitaux avec halo |
| Champ d'étoiles | Voyage type "starfield" 3D |
| Formes géométriques | Polygones rotatifs avec effet glow |

## Montage type éditeur vidéo

Concepts issus de l'étude des éditeurs vidéo (type OpenShot), réimplémentés ici avec du code original :

- **Fondu enchaîné** — choisissez un style de départ et un style d'arrivée : la vidéo bascule progressivement d'un style à l'autre sur les dernières secondes (courbe d'easing smoothstep).
- **Fondu noir** — ouverture et fermeture en fondu vers le noir.
- **Texte animé** — titre sur la vidéo : position (haut/centre/bas), animation (fondu, glissé, pulsation), couleur accordée à la palette.
- **Progression en temps réel** — la génération tourne en tâche de fond ; l'interface affiche « image X / Y » et une barre de progression.

Chaque style se combine avec 6 palettes de couleurs, et se règle par résolution, durée, vitesse, images/s et graine aléatoire (reproductible).

## Installation

```bash
pip install -r requirements.txt
python app.py
```

Puis ouvrir **http://localhost:5000** dans le navigateur.

> `imageio-ffmpeg` embarque son propre binaire ffmpeg : rien d'autre à installer.

## Utilisation

1. Choisir un style, une palette et les réglages — l'**aperçu en direct** se met à jour automatiquement.
2. Cliquer sur **Générer la vidéo MP4**.
3. Prévisualiser le résultat et le **télécharger** (lisible sur YouTube, TikTok, Instagram, etc.).
4. Toutes les vidéos générées restent listées en bas de page (dossier `outputs/`).

## Export GIF

Le format **GIF animé** (sans son) est disponible pour les avatars, Discord et les messageries : résolution réduite à 480 px de large, 12 images/s maximum, boucle infinie.

## Musique personnalisée

Sélectionnez **« Ma musique (fichier importé) »** puis chargez un fichier audio local (MP3, WAV, OGG, M4A, FLAC, AAC, OPUS — 30 Mo max). La piste est bouclée automatiquement si elle est plus courte que la vidéo, avec fondu de sortie. Utilisez uniquement des fichiers dont vous détenez les droits.

## Structure

```
app.py            Serveur Flask (API + interface + file de tâches avec progression)
engine.py         Moteur d'animations, transitions et texte (numpy + Pillow), export MP4
audio.py          Synthèse musicale (numpy) — 4 ambiances d'accompagnement
static/           Interface web (HTML/CSS/JS)
outputs/          Vidéos générées
requirements.txt  Dépendances Python
```
