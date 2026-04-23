# README — Paramétrage de la Septentrio mosaic‑X5 et export CSV PVT

## Objet

Ce document décrit :

1. le paramétrage de la **Septentrio mosaic‑X5** pour produire un log SBF exploitable en post-traitement ;
2. le rôle et le fonctionnement du script **`pvtgeodetic_full.py`** ;
3. le format du **CSV** généré pour exploitation dans des outils comme **Excel**, **LibreOffice Calc**, **QGIS** ou un traitement Python/R.

Le flux visé est le suivant :

**mosaic‑X5 → log SBF → `pvtgeodetic_full.py` → CSV lisible**

---

## 1. Principe général

Le script lit un fichier **SBF** (Septentrio Binary Format) contenant plusieurs blocs GNSS liés au PVT et reconstruit un tableau par époque (`WNc`, `TOW`).

Les blocs pris en charge sont :

- **PVTGeodetic** : position, vitesse, temps, état de solution
- **PosCovGeodetic** : covariance de position
- **VelCovGeodetic** : covariance de vitesse
- **BaseVectorGeod** : vecteur rover ↔ base (ENU, azimut, élévation, âge des corrections)
- **PosLocal** : lu si présent dans le log, mais non exporté si non exploitable

Le résultat final est un **CSV à séparateur virgule** avec :

- une colonne **`datetime_utc`** au format `YYYY-MM-DD HH:MM:SS`
- une ligne d’en-tête avec des noms de champs clairs
- en option, un bloc de **métadonnées commentées** en tête de fichier

---

## 2. Paramétrage recommandé de la mosaic‑X5

### 2.1 Objectif GNSS

La mosaic doit être configurée pour produire une solution GNSS exploitable en :

- **standalone** si aucun service de correction n’est disponible ;
- **RTK float / RTK fixed** si des corrections RTCM sont reçues via NTRIP ou autre lien IP/série.

Pour l’analyse décrite ici, l’objectif nominal est :

- **solution `RTK_FIXED`**
- fichier **SBF** contenant les blocs utiles au PVT

---

### 2.2 Paramétrage réseau pour le NTRIP client

Si la mosaic est reliée à un PC Ubuntu en USB et que ce PC partage sa connexion Internet :

#### Côté Ubuntu

Sur l’interface réseau USB correspondant à la mosaic, configurer l’IPv4 en :

- **Partagée avec d'autres ordinateurs**

Cela active le NAT/DHCP sur cette interface.

#### Côté mosaic

Dans la page **Communication > Ethernet** :

- **Power** : `on`
- **Mode** : `DHCP`

Si l’accès Internet doit passer par le lien USB Ethernet, activer également :

```text
setUSBInternetAccess,on
```

Ensuite, configurer le client NTRIP de la mosaic avec les paramètres du caster :

- hôte
- port
- utilisateur
- mot de passe
- mountpoint

Le contrôle à faire ensuite est simple :

- la mosaic doit obtenir une **adresse IP** ;
- le client NTRIP doit recevoir les corrections ;
- le mode PVT doit pouvoir évoluer vers **RTK_FLOAT** puis **RTK_FIXED**.

---

### 2.3 Paramétrage des sorties SBF

Dans l’interface web de la mosaic, cocher les blocs nécessaires dans les sorties SBF/logging.

Pour le script fourni, les blocs utiles sont :

- **PVTGeodetic**
- **BaseVectorGeod**
- **PosCovGeodetic**
- **VelCovGeodetic**
- **PosLocal**

Remarques :

- **`PosLocal`** peut être présent dans le log sans être exploitable si aucun datum local/transformation locale n’est disponible ;
- si `PosLocal` renvoie systématiquement un état du type `LOCAL_DATUM_UNKNOWN`, ses champs ne sont pas exportés dans le CSV final.

---

### 2.4 Fréquence de sortie

Le script fonctionne aussi bien sur des logs à 1 Hz que sur d’autres fréquences, à condition que les blocs soient cohérents par époque.

En pratique, pour une analyse terrain simple, **1 Hz** est généralement suffisant.

---

### 2.5 Vérification du bon fonctionnement côté mosaic

Avant export, vérifier au minimum :

- **mode de solution** : `RTK_FIXED` si attendu
- **âge des corrections** : faible et stable
- **nombre de satellites utilisés** : cohérent
- **présence des blocs SBF** demandés dans le fichier

Exemple d’indicateurs cohérents observés sur un point fixe en RTK :

- `RTK_FIXED`
- `NO_ERROR`
- `MeanCorrAge ≈ 1 s`
- `NrSV ≈ 18–20`
- vitesses proches de zéro sur un point fixe
- sigma position de l’ordre du millimètre à quelques centimètres

---

## 3. Fonctionnement du programme `pvtgeodetic_full.py`

### 3.1 Rôle du script

Le script :

1. lit le fichier binaire **SBF** ;
2. détecte les blocs utiles ;
3. regroupe les informations par époque GNSS via la clé **(`WNc`, `TOW`)** ;
4. convertit le temps GNSS en **date/heure UTC lisible** ;
5. calcule certains champs dérivés ;
6. écrit un **CSV technique propre**.

---

### 3.2 Blocs utilisés

#### `PVTGeodetic`

Bloc principal utilisé pour :

- semaine GPS (`WNc`)
- temps dans la semaine (`TOW`)
- mode de solution (`fix_mode`)
- état d’erreur (`error`)
- latitude / longitude
- hauteur ellipsoïdale
- ondulation du géoïde
- vitesses `Vn`, `Ve`, `Vu`
- nombre de satellites
- identifiant de référence
- âge moyen des corrections

#### `PosCovGeodetic`

Utilisé pour calculer :

- `sigma_lat_m`
- `sigma_lon_m`
- `sigma_h_m`

#### `VelCovGeodetic`

Utilisé pour calculer :

- `sigma_vn_mps`
- `sigma_ve_mps`
- `sigma_vu_mps`

#### `BaseVectorGeod`

Utilisé pour extraire :

- nombre de bases visibles dans le bloc
- identifiant de la base retenue
- composantes ENU du vecteur base/rover
- longueur de baseline
- azimut
- élévation
- âge des corrections de la baseline

#### `PosLocal`

Le bloc peut être lu, mais ses champs ne sont pas exportés si le datum local n’est pas valide.

---

### 3.3 Conversion du temps

Le script convertit :

- `WNc` = numéro de semaine GPS
- `TOW` = temps dans la semaine en millisecondes

vers une date UTC lisible.

Le champ exporté est :

- **`datetime_utc`**

au format :

```text
YYYY-MM-DD HH:MM:SS
```

Exemple :

```text
2026-04-23 09:45:02
```

Ce format est adapté aux imports standards dans :

- Excel
- LibreOffice Calc
- QGIS
- pandas
- PostgreSQL

---

### 3.4 Champs calculés par le script

Le script ne se contente pas d’exporter les données brutes. Il calcule aussi plusieurs champs utiles.

#### Hauteur approximative au-dessus du niveau moyen de la mer

```text
height_msl_approx_m = height_ellipsoid_m - undulation_m
```

#### Longueur de baseline

```text
base_length_m = sqrt(base_delta_e_m² + base_delta_n_m² + base_delta_u_m²)
```

#### Écarts-types

Les écarts-types sont calculés à partir des termes diagonaux des matrices de covariance.

---

## 4. Utilisation du script

### 4.1 Export CSV avec bloc de métadonnées

```bash
python3 pvtgeodetic_full.py test_geodetic_pvt_rtk.sbf > test_geodetic_pvt_rtk.csv
```

Ce mode écrit :

- un bloc de métadonnées commentées en tête ;
- puis le tableau CSV.

---

### 4.2 Export CSV pur, sans métadonnées

```bash
python3 pvtgeodetic_full.py test_geodetic_pvt_rtk.sbf --no-metadata > test_geodetic_pvt_rtk.csv
```

Ce mode est le plus simple pour un import direct dans un logiciel tiers.

---

## 5. Structure du CSV

### 5.1 Colonnes exportées

Les colonnes prévues sont :

- `datetime_utc`
- `gps_week`
- `tow_ms`
- `fix_mode`
- `error`
- `time_system`
- `datum`
- `lat_deg`
- `lon_deg`
- `height_ellipsoid_m`
- `height_msl_approx_m`
- `vn_mps`
- `ve_mps`
- `vu_mps`
- `nr_sv`
- `reference_id`
- `mean_corr_age_s`
- `sigma_lat_m`
- `sigma_lon_m`
- `sigma_h_m`
- `sigma_vn_mps`
- `sigma_ve_mps`
- `sigma_vu_mps`
- `base_count`
- `base_reference_id`
- `base_length_m`
- `base_delta_e_m`
- `base_delta_n_m`
- `base_delta_u_m`
- `base_azimuth_deg`
- `base_elevation_deg`
- `base_corr_age_s`

---

### 5.2 Signification technique synthétique

#### Position

- `lat_deg`, `lon_deg` : coordonnées géographiques en degrés décimaux
- `height_ellipsoid_m` : hauteur ellipsoïdale
- `height_msl_approx_m` : hauteur approximative par rapport au niveau moyen de la mer

#### Vitesse

- `vn_mps` : vitesse Nord
- `ve_mps` : vitesse Est
- `vu_mps` : vitesse verticale

#### Qualité

- `fix_mode` : type de solution GNSS
- `error` : état d’erreur retourné par le récepteur
- `nr_sv` : nombre de satellites utilisés
- `mean_corr_age_s` : âge moyen des corrections
- `sigma_*` : estimation de dispersion dérivée des covariances

#### Baseline base/rover

- `base_count` : nombre de vecteurs base présents dans le bloc
- `base_reference_id` : identifiant de la base
- `base_delta_e_m`, `base_delta_n_m`, `base_delta_u_m` : composantes ENU
- `base_length_m` : longueur de baseline
- `base_azimuth_deg` : azimut de la baseline
- `base_elevation_deg` : élévation de la baseline
- `base_corr_age_s` : âge des corrections associé au vecteur

---

## 6. Bloc de métadonnées

En mode standard, le fichier commence par des lignes commentées avec `#`.

Exemple :

```text
# metadata_version,1
# source_file,test_geodetic_pvt_rtk.sbf
# export_generated_utc,2026-04-23 12:00:00
# field_separator,comma
# datetime_timezone,UTC
# datetime_format,YYYY-MM-DD HH:MM:SS
# blocks_pvtgeodetic,8
# blocks_poscovgeodetic,8
# blocks_velcovgeodetic,8
# blocks_basevectorgeod,8
# blocks_poslocal,8
# epochs,8
# start_utc,2026-04-23 09:45:02
# end_utc,2026-04-23 09:45:09
# duration_s,7.0
```

Ce bloc sert à :

- documenter le fichier exporté ;
- vérifier rapidement sa cohérence ;
- conserver des informations de contexte sans mélanger cela avec les données tabulaires.

---

## 7. Champs volontairement supprimés

Certains champs ne sont pas exportés volontairement.

### `PosLocal`

Dans les cas où la mosaic ne dispose pas d’un datum local valide, `PosLocal` peut renvoyer des états non exploitables comme :

- `LOCAL_DATUM_UNKNOWN`
- coordonnées vides ou non valides
- valeurs sentinelles du type `-2e10`

Dans ce cas, ces champs sont exclus du CSV pour éviter :

- des colonnes polluées ;
- des ambiguïtés d’interprétation ;
- des erreurs d’import ou d’analyse.

---

## 8. Vérifications recommandées après export

Après génération du CSV, contrôler :

1. **le nombre d’epochs**
2. **la durée couverte**
3. **le mode de solution**
4. **l’âge des corrections**
5. **la stabilité de la baseline**
6. **la cohérence des sigma**

Exemple d’interprétation sur point fixe RTK :

- `fix_mode = RTK_FIXED`
- `error = NO_ERROR`
- `mean_corr_age_s ≈ 1`
- `vn_mps`, `ve_mps`, `vu_mps` proches de 0
- `sigma_lat_m`, `sigma_lon_m`, `sigma_h_m` faibles et stables
- `base_length_m` quasi constante

---

## 9. Exemple de ligne CSV

```csv
datetime_utc,gps_week,tow_ms,fix_mode,error,time_system,datum,lat_deg,lon_deg,height_ellipsoid_m,height_msl_approx_m,vn_mps,ve_mps,vu_mps,nr_sv,reference_id,mean_corr_age_s,sigma_lat_m,sigma_lon_m,sigma_h_m,sigma_vn_mps,sigma_ve_mps,sigma_vu_mps,base_count,base_reference_id,base_length_m,base_delta_e_m,base_delta_n_m,base_delta_u_m,base_azimuth_deg,base_elevation_deg,base_corr_age_s
2026-04-23 09:45:02,2415,380720000,RTK_FIXED,NO_ERROR,GPS,WGS84/ITRS,46.142300307,-1.157208296,58.459,9.516,-0.000,-0.001,-0.001,19,0,1.00,0.006,0.012,0.012,0.006,0.008,0.008,1,0,47.061,-23.826,39.681,8.517,329.01,10.42,1.00
```

---

## 10. Limites connues

- le CSV ne remplace pas un post-traitement géodésique complet ;
- `height_msl_approx_m` reste une grandeur calculée à partir de l’ondulation exportée ;
- `PosLocal` n’est utile que si la transformation locale est effectivement configurée côté récepteur ;
- si le fichier SBF ne contient que quelques secondes de données, le script ne peut pas reconstituer une acquisition plus longue.

---

## 11. Bonnes pratiques terrain

- vérifier que le log SBF dure bien aussi longtemps que l’acquisition réelle ;
- conserver les fichiers `.sbf` bruts ;
- exporter ensuite en CSV pour l’analyse ;
- pour un usage SIG, privilégier les colonnes :
  - `datetime_utc`
  - `lat_deg`
  - `lon_deg`
  - `height_ellipsoid_m` ou `height_msl_approx_m`
- pour un usage diagnostic RTK, surveiller surtout :
  - `fix_mode`
  - `error`
  - `mean_corr_age_s`
  - `nr_sv`
  - `sigma_*`
  - `base_*`

---

## 12. Résumé opérationnel

### Paramétrage minimum mosaic

- Ethernet/USB IP opérationnel si NTRIP via PC
- client NTRIP configuré
- sortie/log SBF avec :
  - `PVTGeodetic`
  - `PosCovGeodetic`
  - `VelCovGeodetic`
  - `BaseVectorGeod`
  - `PosLocal`

### Commande d’export

Avec métadonnées :

```bash
python3 pvtgeodetic_full.py test_geodetic_pvt_rtk.sbf > test_geodetic_pvt_rtk.csv
```

Sans métadonnées :

```bash
python3 pvtgeodetic_full.py test_geodetic_pvt_rtk.sbf --no-metadata > test_geodetic_pvt_rtk.csv
```

### Résultat

Un CSV technique propre, directement exploitable pour :

- contrôle qualité RTK
- analyse temporelle
- tableur
- QGIS
- scripts Python/R

