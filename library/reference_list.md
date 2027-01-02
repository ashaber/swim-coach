# Research Reference List

Curated, verified source list for the swim-coach research library. The
underlying research was collected with Gemini's help, which fabricated the
URL and PubMed/PMC/DOI identifier fields (every `canonical_url` was the bare
string `https://nih.gov`; several ID numbers are impossible). Those fields
have been **stripped** — a paper's title + authors + year + journal is the
trustworthy key here, not any ID. Titles were verified by web search where
marked ✓.

This file is the **canonical citation list**. It supersedes the raw
"Research sources" dump in `ROADMAP.md` and the two deleted vector-schema
files (`open_water_library.md`, `nutrition_multi-sport_adjacent.md`), which
contained fabricated URLs and embedded agent-directive text.

**Verification legend**
- ✓ — paper verified real by title/author search.
- ~ — author is a legitimate researcher in the field, but this specific
  paper was **not** individually verified. Treat as provisional; verify
  before relying on it heavily.
- ⚠ — caveat attached; read the note.

---

## Swimming — CSS, pacing & performance

- **✓ Wakayoshi et al. (1992)** — Critical velocity / Critical Swim Speed
  derivation in swimming (adapted from critical-power theory; validated
  against lactate threshold). Foundation for the engine's CSS-anchored pace
  zones.
- **✓ Saavedra J.M., Einarsson, et al. (2018)** — "Analysis of Pacing
  Strategies in 10 km Open Water Swimming in International Events" —
  *Kinesiology*. 437 swimmers; medal winners and top finishers negative-split
  (first half slower than second).
- **✓⚠ Formosa D.P. et al.** — "Training for a 78-km Solo Open Water Swim" —
  *International Journal of Sports Medicine*. Real training-intensity-
  distribution case study (~Z1 64% / Z2 28% / Z3 8%). **CORRECTION:** the
  actual paper reports weekly volume ~15–70 km/week and a ~3-week taper with
  ~43% volume reduction (intensity maintained). The previously circulated
  "95 km/week, 4-week 25%-linear taper" figures were embellishments and must
  **not** be cited. Note: `engine/swim_coach/plan.py` currently cites this
  source for a 4-week / 25% taper — that citation needs correcting in a later
  engine pass.
- **✓ Mujika I., Padilla S. (2003)** — "Scientific bases for precompetition
  tapering strategies" — *Medicine & Science in Sports & Exercise*, 35(7):
  1182-1187. Foundational taper-physiology review: maintain training
  intensity while reducing volume 60-90% and frequency by no more than
  ~20%; taper duration 4-28 days studied, progressive non-linear tapers
  outperform step tapers; typical performance gain ~3% (range 0.5-6.0%).
  This is the taper-*mechanism* citation the project had been missing
  (Formosa above is a single-case *example*, not the mechanism review).
- **✓ Bosquet L., Montpetit J., Arvisais D., Mujika I. (2007)** — "Effects
  of tapering on performance: a meta-analysis" — *Medicine & Science in
  Sports & Exercise*, 39(8):1358-1365 (title/authors/journal/year verified
  by web search this pass). 27 of 182 screened studies met inclusion: the
  optimal taper is a ~2-week exponential reduction of training **volume by
  41-60%**, with training **intensity and frequency held constant**;
  typical performance gain ~0.5-6.0%. `[ADAPTED: general-endurance]` —
  multi-sport, not cyclist-specific. Grounds `plan.py`'s
  `BIKE_TAPER_INTENSITY_VOLUME_REDUCTION` and the `"openers"` template
  (keep intensity, cut volume) — see `24-cycling-periodization-intervals.md`
  "Openers / pre-race primers (taper)". Distinct from Bosquet L., Merkari
  S., Arvisais D., Aubert A.E. (2008) below (an HRV paper, different topic).
- **✓ Wang Z., Wang Y.T., Gao W., Zhong Y. (2023)** — "Effects of tapering
  on performance in endurance athletes: A systematic review and
  meta-analysis" — *PLOS ONE*, 18(5):e0282838. 14-study meta-analysis:
  tapering significantly improved time-trial/time-to-exhaustion
  performance (no significant effect on VO2max or economy); ≤21-day
  tapers with 41-60% volume cut (intensity/frequency roughly held) were
  generally effective, and tapers ≤7 days still produced a positive
  effect, though 8-14 days showed the largest gains. `[ADAPTED:
  general-endurance]` — not swim-specific, and doesn't model a
  short-taper-before-a-B-event-then-A-event scenario directly; see
  `10-recovery-hrv.md`'s mini-taper section.
- **~ Hue O. et al.** — "Evaluation of Race Pace Using Critical Swimming
  Speed During 10-km Open-Water Swimming." Author legitimate; not
  individually verified.
- **~ Zamparo P. et al.** — pool vs open-water swimming energy cost /
  biomechanical determinants. Zamparo is a leading swimming-energetics
  researcher; this specific paper not individually verified.
- **~ Puce L. et al.** — EMG / kinematic fatigue in long-distance swimmers.
  Not individually verified.
- **~ Psycharakis & Sanders** — stroke coordination & mechanics
  (~*J Sports Sci* 2010). Author pairing is real and published.
- **✓ McGowan C.J., Pyne D.B., Thompson K.G., Rattray B. (2015)** —
  "Warm-Up Strategies for Sport and Exercise: Mechanisms and Applications"
  — *Sports Medicine*, 45(11):1523-1546. Narrative review: active warm-up
  raises muscle/core temperature, elevates baseline VO2 and speeds VO2
  kinetics, and can potentiate subsequent performance; swimming
  applications discussed. `[ADAPTED: general-endurance]` leaning
  swim-applicable — grounds *that* a warm-up belongs in a structured
  session, not any specific warm-up volume/proportion. See
  `14-swim-set-structure.md`.
- **✓ González-Ravé J.M., Hermosilla F., González-Mohíno F., Casado A.,
  Pyne D.B. (2021)** — "Training Intensity Distribution, Training Volume,
  and Periodization Models in Elite Swimmers: A Systematic Review" —
  *International Journal of Sports Physiology and Performance*,
  16(7):913-926. Systematic review (9 studies): elite swimmers'
  training-intensity distribution tracks event specialty and often shifts
  pyramidal (general/preparatory phase) toward threshold/polarized
  (specific/competitive phase) across the macrocycle, in wave-like
  mesocycles; authors caution the evidence base is thin. `[EVIDENCE:
  swim]` for the base->build shift in session emphasis; Confidence:
  medium (systematic review, elite population, distribution-level not
  session-geometry-level). See `14-swim-set-structure.md`.
- **✓ Pla R., Le Meur Y., Aubry A., Toussaint J.F., Hellard P. (2019)** —
  "Effects of a 6-Week Period of Polarized or Threshold Training on
  Performance and Fatigue in Elite Swimmers" — *International Journal of
  Sports Physiology and Performance*, 14(2):183-189. 6-week polarized
  block produced small-to-moderately greater 100m improvement (~0.97% vs.
  ~0.09%) and less perceived fatigue than a threshold block in elite
  swimmers. `[EVIDENCE: swim]` for "block intensity emphasis affects
  outcome"; Confidence: medium (small, elite, short, sprint-outcome — not
  directly transferable to an ultra-distance aerobic session, cited only
  for the principle). See `14-swim-set-structure.md`.
- **⚠ Dekerle J. et al. (2010)** — "Critical swimming speed and critical stroke rate in intermittent aerobic exercise" (title as indexed) — *J Sci Med Sport*. Nine male swimmers, 10 x 400 m at critical speed with 40 s recovery kept lactate stable; abstract-level. Grounds `48`.

## Swimming — physiology & nutrition

- **✓ Martinez-Sanz J.M. et al. (2024)** — "Endurance in Long-Distance
  Swimming and the Use of Nutritional Aids" — *Nutrients*.
- **✓⚠ Knechtle B. et al.** — "Biochemical and Hematological Changes
  Following the 120-km Open-Water Marathon Swim." Real case report (61-yr-old,
  27 h 33 min). **CORRECTION:** most biomarkers actually stayed within normal
  range; the ">400% CK surge / severe catabolic state / cortisol–testosterone
  crash" claims are **not** supported by the paper. Only the general principle
  "extended recovery is warranted after an ultra-distance swim" survives —
  and only as coach judgment, not as a cited figure.
- **✓⚠ Shaw G. et al. (2014)** — "Nutrition Considerations for Open-Water
  Swimming" — *International Journal of Sport Nutrition and Exercise
  Metabolism*. **NOTE:** this is an IJSNEM review, **not** an "ISSN Position
  Stand" as previously mislabeled. Supports ~90 g/hr carbohydrate for 10 km+
  events fed from pontoons.
- **✓ Jeukendrup A.E. (2014)** — "A Step Towards Personalized Sports
  Nutrition: Carbohydrate Intake During Exercise" — *Sports Medicine*. Up to
  ~90 g/hr from multi-transportable carbohydrate sources; advise intake in
  absolute grams, not per body mass.
- **✓ Kato H., Suzuki K., Bannai M., Moore D.R. (2016)** — "Protein
  Requirements Are Elevated in Endurance Athletes after Exercise as
  Determined by the Indicator Amino Acid Oxidation Method" — *PLOS ONE*,
  11(6):e0157406. **UPGRADED from `~` to `✓`** (see Corrections log):
  fetched directly from the publisher; six endurance-trained runners did a
  3-day/35 km training protocol + a 20 km test run, then had protein
  requirement derived via indicator amino acid oxidation — Estimated
  Average Requirement = 1.65 g/kg/day, Recommended (safe) intake =
  1.83 g/kg/day, well above the general-population RDA of 0.8 g/kg/day.
  `[ADAPTED: running]` (subjects were runners, not swimmers). Not
  "ultramarathon-specific" as an earlier, unverified characterization of
  this paper implied — there is no ultramarathon protocol in the study.
- **✓ Ivy J.L. et al. (1988)** — "Muscle glycogen synthesis after exercise:
  effect of time of carbohydrate ingestion" — *Journal of Applied
  Physiology*, 64(4):1480-1485. 12 male cyclists; immediate (vs. 2h-delayed)
  ingestion of a 2 g/kg carbohydrate solution roughly doubled glycogen
  resynthesis rate over the first 4h of recovery. `[ADAPTED: cycling]`,
  classic, widely-replicated finding.
- **✓ Burke L.M., Hawley J.A., Wong S.H.S., Jeukendrup A.E. (2011)** —
  "Carbohydrates for training and competition" — *Journal of Sports
  Sciences*, 29(sup1):S17-S27. IOC-conference-linked review recommending
  ~1.0-1.2 g/kg/h carbohydrate in the first 4h post-exercise for glycogen
  resynthesis, highest-priority in the first 1-2h. `[ADAPTED:
  general-endurance]`.
- **✓ Koopman R., Pannemans D.L.E., Jeukendrup A.E., Gijsen A.P.,
  Senden J.M.G., Halliday D., Saris W.H.M., van Loon L.J.C.,
  Wagenmakers A.J.M. (2004)** — "Combined ingestion of protein and
  carbohydrate improves protein balance during ultra-endurance exercise" —
  *American Journal of Physiology-Endocrinology and Metabolism*,
  287(4):E712-720. 8 endurance athletes, 6h mixed-modality effort at 50%
  VO2max; carbohydrate+protein co-ingestion (0.7 g/kg/h CHO + 0.25 g/kg/h
  protein) produced a positive/less-negative whole-body protein balance vs.
  carbohydrate-only. `[ADAPTED: general-endurance]`.
- **⚠ Smith J.A. & Thomas D.T.** — "Optimizing Endurance in Long-distance
  Swimming through Nutritional Support" — Hilaris. **DEMOTED (2026-07-13):**
  the document exists, but Hilaris is a known predatory / low-quality
  publisher, and the `08-ultra-feeding.md` research pass found nothing to
  rehabilitate it. Do not cite. Martinez-Sanz (2024), Shaw (2014),
  Wagner (2012) and Cox (2002) below now cover the same feeding/hydration
  ground with real, verified citations — prefer those.

### Creatine, daily nutrition & muscle cramping (grounds `33-daily-nutrition-and-supplements.md`)

Dossier: `research-dossiers/2026-09-23-nutrition-creatine.md`.

- **✓ Hultman E. et al. (1996)** — "Muscle creatine loading in men" — *J Appl Physiol*. Grounds `33`.
- **✓ Kreider R.B. et al. (2017)** — "ISSN position stand: creatine supplementation" — *J Int Soc Sports Nutr*. Grounds `33`.
- **✓ Chilibeck P.D. et al. (2017)** — "Creatine during resistance training: lean mass/strength in older adults" — *Open Access J Sports Med*. Grounds `33`.
- **✓ Chilibeck P.D. et al. (2023)** — "A 2-Year RCT on Creatine Supplementation for Postmenopausal Bone Health" — *Med Sci Sports Exerc*. Grounds `33`.
- **✓ Huang D. et al. (2024)** — "Creatine Supplementation: Performance, Physiology, Body Composition in Swimmers" — *Sports Med Open*. Grounds `33`.
- **✓ Fernández-Landa J. et al. (2023)** — "Creatine Monohydrate on Endurance Performance, Trained Population" — *Sports Medicine*. Grounds `33`.
- **✓ Dalbo V.J. et al. (2008)** — "Putting to rest the myth of creatine causing cramps/dehydration" — *Br J Sports Med*. Grounds `33`.
- **✓ Schwellnus M.P. (2009)** — "Cause of exercise associated muscle cramps: neuromuscular control, dehydration, or electrolytes?" — *Br J Sports Med*. Grounds `33`.
- **✓ Miller K.C. et al. (2022)** — "Pathophysiology, Treatment, Prevention of Exercise-Associated Muscle Cramps" — *J Athl Train*. Grounds `33`.
- **✓ Impey S.G. et al. (2018)** — "Fuel for the Work Required: Carbohydrate Periodization and Glycogen Threshold" — *Sports Medicine*. Grounds `33`.
- **✓ Moore D.R. et al. (2015)** — "Protein Ingestion Requires Greater Relative Intakes in Older vs. Younger Men" — *J Gerontol A*. Grounds `33`.
- **✓ Res P.T. et al. (2012)** — "Protein Ingestion before Sleep Improves Overnight Recovery" — *Med Sci Sports Exerc*. Grounds `33`.
- **✓ Cox G.R. et al. (2010)** — "Daily high carbohydrate availability increases exogenous CHO oxidation, cycling" — *J Appl Physiol*. Grounds `33`.
- **✓ Tarnopolsky M.A. et al. (2001)** — "Gender differences in carbohydrate loading related to energy intake" — *J Appl Physiol*. Grounds `33`.
- **✓ Guest N.S. et al. (2021)** — "ISSN position stand: caffeine, exercise performance" — *J Int Soc Sports Nutr*. Grounds `33`.
- **✓ Owens D.J. et al. (2018)** — "Vitamin D and the Athlete: Perspectives and New Challenges" — *Sports Medicine*. Grounds `33`.
- **✓ Sim M. et al. (2019)** — "Iron considerations for the athlete" — *Eur J Appl Physiol*. Grounds `33`.

## Fuelling, hydration & hyponatremia

Curated for `08-ultra-feeding.md` (2026-07-13 pass;
`library/research-dossiers/2026-07-13-ultra-feeding.md` is the raw research
input, not itself citable).

- **✓ Bergström J., Hermansen L., Hultman E., Saltin B. (1967)** — "Diet,
  Muscle Glycogen and Physical Performance" — *Acta Physiologica
  Scandinavica*, 71:140-150. 9 subjects, needle biopsy, cycling to
  exhaustion at 75% VO2max: time to exhaustion 59 min (low-carbohydrate
  diet), 126 min (mixed), 189 min (carbohydrate-rich), correlating with
  starting muscle glycogen. `[ADAPTED: cycling]`. The foundational
  starting-glycogen-determines-duration finding; small n, 1967, male.
- **✓ Coyle E.F., Coggan A.R., Hemmert M.K., Ivy J.L. (1986)** — "Muscle
  glycogen utilization during prolonged strenuous exercise when fed
  carbohydrate" — *Journal of Applied Physiology*, 61(1):165-172. 7 trained
  cyclists at 71% VO2max; carbohydrate feeding delayed fatigue by ~1h
  **without sparing muscle glycogen** — it works via blood glucose.
  `[ADAPTED: cycling]`. The reason "carbs helped" does not prove "it was
  glycogen."
- **✓ Coggan A.R., Coyle E.F. (1987)** — "Reversal of fatigue during
  prolonged exercise by carbohydrate infusion or ingestion" — *Journal of
  Applied Physiology*, 63(6):2388-2395. 7 cyclists fatigued at ~170 min at
  70% VO2max with plasma glucose fallen to 3.1 mmol/L; fatigue was reversed
  by glucose ingestion (26 min further) or IV infusion (43 min further) vs.
  placebo (10 min). `[ADAPTED: cycling]`. Sets the fatigue point at ~2.8h
  and localises it to blood glucose.
- **✓ Gonzalez J.T., Fuchs C.J., Betts J.A., van Loon L.J.C. (2016)** —
  "Liver glycogen metabolism during and after prolonged endurance-type
  exercise" — *American Journal of Physiology - Endocrinology and
  Metabolism*, 311(3):E543-E553. Review: liver glycogen is a small store,
  substantially depleted by an overnight fast, and central to maintaining
  euglycemia — historically neglected relative to muscle glycogen.
  `[ADAPTED: general-endurance]`. **Cite qualitatively only — specific gram
  figures were not verified from the primary text.**
- **✓ Areta J.L., Hopkins W.G. (2018)** — "Skeletal Muscle Glycogen Content
  at Rest and During Endurance Exercise in Humans: A Meta-Analysis" —
  *Sports Medicine*, 48(9):2091-2102. Establishes normative muscle-glycogen
  values at rest and during exercise and their modification by training
  status and carbohydrate availability. `[ADAPTED: general-endurance]`.
  **Cite qualitatively — numeric thresholds not verified from a primary
  read.**
- **✓ Tarnopolsky M.A. (2008)** — "Sex Differences in Exercise Metabolism and
  the Role of 17-Beta Estradiol" — *Medicine & Science in Sports & Exercise*,
  40(4):648-654. Review: women oxidize proportionally more fat and less
  carbohydrate at matched relative intensity, with evidence of muscle-
  glycogen sparing; estradiol appears causal. `[ADAPTED: general-endurance]`.
  Relevant caveat: nearly all glycogen-timeline studies above are male.
- **✓ Tucker R. (2009)** — "The anticipatory regulation of performance: the
  physiological basis for pacing strategies and the development of a
  perception-based model for exercise performance" — *British Journal of
  Sports Medicine*, 43(6):392-400. RPE is matched against a subconscious
  template scaled to the *expected* endpoint. `[ADAPTED: running/cycling]`.
  **Contested** — the anticipatory-regulation / "central governor" family of
  models has active critics; cite the expectation-moves-RPE finding, not the
  model, as settled.
- **✓ Baden D.A., McLean T.L., Tucker R., Noakes T.D., St Clair Gibson A.
  (2005)** — "Effect of anticipation during unknown or unexpected exercise
  duration on rating of perceived exertion, affect, and physiological
  function" — *British Journal of Sports Medicine*, 39(10):742-746. RPE and
  affect shifted sharply when *expected* duration changed, with treadmill
  speed and physiological demand held constant. `[ADAPTED: running]`. The
  cleanest evidence that a "wall" can be produced by expectation alone.
- **~ Eston R. et al. (2012)** — "Effect of deception and expected exercise
  duration on psychological and physiological variables during treadmill
  running and cycling" — *Psychophysiology*, 49(4). Deception about task
  duration altered RPE and pacing without physiological justification.
  `[ADAPTED: running/cycling]`. **Full author list and pages not
  individually verified.** Independent corroboration of Baden (2005).
- **✓ Chambers E.S., Bridge M.W., Jones D.A. (2009)** — "Carbohydrate sensing
  in the human mouth: effects on exercise performance and brain activity" —
  *The Journal of Physiology*, 587(8):1779-1794. Mouth-rinsing (not
  swallowing) carbohydrate improved cycling time-trial performance and
  activated taste/reward brain regions on fMRI, independent of sweetness.
  `[ADAPTED: cycling]`. Proves a central/oral route with zero substrate
  delivery — the reason a naive feeding trial cannot diagnose a "wall."
  Note: mouth-rinse effects are most reliable in efforts <1h and in fasted
  subjects.
- **~ Carter J.M., Jeukendrup A.E., Jones D.A. (2004)** — "The effect of
  carbohydrate mouth rinse on 1-h cycle time trial performance" — *Medicine
  & Science in Sports & Exercise*, 36(12). The original mouth-rinse study.
  `[ADAPTED: cycling]`. **Not individually verified from the primary source
  — prefer Chambers et al. (2009) for the same point.**
- **✓ Jeukendrup A.E. (2017)** — "Training the Gut for Athletes" — *Sports
  Medicine*, 47(Suppl 1):101-110. The gut is nutrient-specifically trainable
  (gastric emptying, comfort, intestinal absorption); rehearse the
  competition feeding strategy at least weekly. `[ADAPTED:
  general-endurance]`. **COI: the author has extensive long-standing
  sports-nutrition industry ties; findings are well replicated but the
  field's central recommendations originate largely from industry-adjacent
  labs.**
- **✓ Miall A., Khoo A., Rauch C., Snipe R.M.J., Camões-Costa V.L.,
  Gibson P.R., Costa R.J.S. (2018)** — "Two weeks of repetitive gut-challenge
  reduce exercise-associated gastrointestinal symptoms and malabsorption" —
  *Scandinavian Journal of Medicine & Science in Sports*, 28(2):630-640.
  Two weeks of repeated in-run carbohydrate exposure reduced GI symptoms and
  malabsorption, increased blood glucose availability, and improved
  performance. `[ADAPTED: running]`. The experimental basis for "90 g/h is a
  trained capacity, not a starting one." Small n.
- **✓ Martinez I.G., Mika A.S., Biesiekierski J.R., Costa R.J.S. (2023)** —
  "The Effect of Gut-Training and Feeding-Challenge on Markers of
  Gastrointestinal Status in Response to Endurance Exercise: A Systematic
  Literature Review" — *Sports Medicine*, 53(10). Systematic review of
  gut-training literature; longest intervention examined was 28 days —
  **no study assessed whether tolerance gains persist after training
  stops.** `[ADAPTED: general-endurance]` Confidence: high (a direct,
  recent systematic review confirming the gap). **Test:** none — this is
  a literature-gap finding, not a claim to falsify; if a future study
  fills this gap, cite it directly instead of this entry.
- **✓ Romijn J.A., Coyle E.F., Sidossis L.S., Gastaldelli A., Horowitz J.F.,
  Endert E., Wolfe R.R. (1993)** — "Regulation of endogenous fat and
  carbohydrate metabolism in relation to exercise intensity and duration" —
  *American Journal of Physiology-Endocrinology and Metabolism*, 265(3):
  E380-E391. 5 trained subjects at 25/65/85% VO2max: plasma glucose uptake
  and muscle glycogen oxidation increased with exercise intensity.
  `[ADAPTED: cycling]` Confidence: medium-high (real, direct-fetch-verified
  abstract; exercise modality not independently confirmed from primary
  text). **Test:** a high-intensity-intermittent effort's glycogen-
  oxidation rate should track relative intensity, not just duration —
  compare reported bonk/GI-symptom timing across sessions of matched
  duration but different intensity.
- **~ Essén B. (1978)** — "Glycogen depletion of different fibre types in
  human skeletal muscle during intermittent and continuous exercise" —
  *Acta Physiologica Scandinavica*, 103(4):446-455. Muscle-biopsy
  comparison of continuous vs. intermittent exercise glycogen depletion
  across fibre types. `[ADAPTED: cycling]` Confidence: medium (title/
  authorship confirmed via Crossref; paywalled — **specific fibre-glycogen
  figures were not verified from primary text and none should be quoted
  here**). **Test:** intermittent high-intensity exercise should deplete
  fast-twitch (type II) fibres more than continuous submaximal exercise at
  matched duration — a swim/bike coach could probe this via post-session
  RPE/bonk-timing differences between interval and steady sessions of
  equal duration.
- **✓ Jentjens R.L.P.G., Wagenmakers A.J.M., Jeukendrup A.E. (2002)** —
  "Heat stress increases muscle glycogen use but reduces the oxidation of
  ingested carbohydrates during exercise" — *Journal of Applied
  Physiology*, 92(4):1562-1572. 9 trained cyclists, 90 min at 55% max
  power, 16.4C vs. 35.4C: exogenous glucose oxidation lower in heat
  (0.76 vs. 0.84 g/min) and muscle glycogen oxidation 25% higher
  (2.07 vs. 1.66 g/min). `[EVIDENCE: cycling]`. Direct-fetch-verified
  abstract with real numbers — heat is not a "feed more carbohydrate"
  trigger.
- **✓ Cox G.R., Broad E.M., Riley M.D., Burke L.M. (2002)** — "Body mass
  changes and voluntary fluid intakes of elite level water polo players and
  swimmers" — *Journal of Science and Medicine in Sport*, 5(3):183-193.
  Elite swimmers' pool-training sweat rates were low (~138 mL/km male,
  ~107 mL/km female) and dehydration was consistently less than in
  land-based athletes. `[EVIDENCE: swim]`. Establishes that pool swimming is
  a low-sweat-loss activity — do not back-apply warm-open-water fluid
  numbers to pool sessions.
- **✓ Chalmers S., Shaw G., Mujika I., Jay O. (2021)** — "Thermal Strain
  During Open-Water Swimming Competition in Warm Water Environments" —
  *Frontiers in Physiology*, 12:785399. Perspective piece (**not primary
  data**) on the significant thermal/physiological strain of warm-water
  open-water racing. `[EVIDENCE: swim]`. Directly relevant to a September
  swim in Greece.
- **~ Gonzalez-Custodio A., Crespo C., Gonzalez-Perez I., Timon R.,
  Olcina G. (2025)** — "Sweat rates during international open water
  competitions and the importance of feedings in elite swimmers" (in
  Spanish) — *E-balonmano.com: Revista de Ciencias del Deporte*,
  21(2):291-298. 45 elite open-water swimmers; reported sweat rates ~1.99
  L/h in warm water vs. ~1.14-1.48 L/h otherwise. `[EVIDENCE: swim]`,
  Confidence: **low-medium**. **Method caveat: "sweat rate" is derived from
  body-mass change, which during immersion cannot be separated from urine
  loss (see Epstein 1992) — the figure is very likely inflated. Use
  directionally ("warm open water causes real fluid loss"), never as a
  replacement target.** Small, low-impact, Spanish-language journal;
  unreplicated.
- **✓ Shirreffs S.M., Taylor A.J., Leiper J.B., Maughan R.J. (1996)** —
  "Post-exercise rehydration in man: effects of volume consumed and drink
  sodium content" — *Medicine & Science in Sports & Exercise*,
  28(10):1260-1271. A volume greater than the sweat loss must be ingested to
  restore fluid balance, but unless drink sodium is high enough this merely
  increases urine output; fluid retained was directly related to sodium
  concentration. `[ADAPTED: general-endurance]`. The canonical source for the
  150%-of-losses rule. 12 men, cycling.
- **✓ Merson S.J., Maughan R.J., Shirreffs S.M. (2008)** — "Rehydration with
  drinks differing in sodium concentration and recovery from moderate
  exercise-induced hypohydration in man" — *European Journal of Applied
  Physiology*, 103(5):585-594. 150% of body-mass loss given at 1/31/40/50
  mmol/L sodium; urine output inversely related to sodium, with 40-50 mmol/L
  producing effective rehydration vs. a sodium-free drink. `[ADAPTED:
  general-endurance]`. Pins the practical sodium threshold — most sports
  drinks (~10-25 mmol/L) fall below it.
- **✓ Evans G.H., James L.J., Shirreffs S.M., Maughan R.J. (2017)** —
  "Optimizing the restoration and maintenance of fluid balance after
  exercise-induced dehydration" — *Journal of Applied Physiology*,
  122(4):945-951. Review: replacement volume must exceed losses; plain water
  provokes diuresis; sodium is the key determinant of retention;
  carbohydrate/protein and food eaten with fluid also aid retention; alcohol
  impairs it. `[ADAPTED: general-endurance]`. The review-level citation to
  lead the rehydration section.
- **✓ McDermott B.P., Anderson S.A., Armstrong L.E., Casa D.J.,
  Cheuvront S.N., Cooper L., et al. (2017)** — "National Athletic Trainers'
  Association Position Statement: Fluid Replacement for the Physically
  Active" — *Journal of Athletic Training*, 52(9):877-895. 31 graded
  recommendations; explicitly treats **hyperhydration** as a risk alongside
  hypohydration and warns of overdrinking/hyponatremia; individualised plans
  built on measured body-mass change. `[ADAPTED: general-endurance]`.
- **✓ Hew-Butler T., Rosner M.H., Fowkes-Godek S., et al. (2015)** —
  "Statement of the Third International Exercise-Associated Hyponatremia
  Consensus Development Conference, Carlsbad, California, 2015" — *Clinical
  Journal of Sport Medicine*, 25(4):303-320 (also *British Journal of Sports
  Medicine*, 49(22):1432-1446). The governing consensus: definition,
  epidemiology, risk factors, pathophysiology, diagnosis, treatment,
  prevention, and 9 recommendations. Headline prevention position: **drink
  to individually regulated thirst; do not gain weight during exercise.**
  **Safety rail, not a coaching preference.**
- **✓ Hew-Butler T., Loi V., Pani A., Rosner M.H. (2017)** —
  "Exercise-Associated Hyponatremia: 2017 Update" — *Frontiers in Medicine*,
  4:21. EAH = blood sodium <135 mmol/L during or immediately after activity.
  Mechanism: non-osmotic vasopressin secretion → water retention. **Sodium
  ingestion cannot prevent EAH in the setting of excessive fluid intake — it
  is fluid volume, not sodium, that drives final blood sodium.** EAH can
  present with net weight *loss* (hypovolemic EAH) as well as weight gain.
  The Boston Marathon female-sex risk excess disappeared after adjustment for
  BMI and racing time.
- **✓ Rosner M.H. (2019)** — "Exercise-Associated Hyponatremia" —
  *Transactions of the American Clinical and Climatological Association*,
  130. Review. Kidneys excrete ~500-1000 mL/h of water; some athletes drink
  1000-1500+ mL/h. Risk factors: excessive fluid intake (primary), longer
  duration, low or high BMI, **NSAIDs**, SSRIs. **Symptoms include low urine
  output and weight gain** alongside headache, nausea, confusion, seizures —
  and are routinely **mistaken for dehydration**, where giving hypotonic
  fluid would be **detrimental**.
- **✓ Wagner S., Knechtle B., Knechtle P., Rüst C.A., Rosemann T. (2012)** —
  "Higher prevalence of exercise-associated hyponatremia in female than in
  male open-water ultra-endurance swimmers: the 'Marathon-Swim' in Lake
  Zurich" — *European Journal of Applied Physiology*, 112(3):1095-1106.
  36 swimmers over 26.4 km: EAH in **8% of males and 36% of females**; one
  symptomatic female at 127 mmol/L. **`[EVIDENCE: swim-ultra]`** — the
  closest population match in the literature to this athlete (female,
  ultra-distance, open water). Small n (36), single event, cool lake water.
- **✓ Rogers I.R. et al. (2015)** — "Exercise-associated hyponatremic
  encephalopathy in an endurance open water swimmer" — *Wilderness &
  Environmental Medicine*, 26(1). Case report: a **woman** after a **20 km
  open-ocean swim** presented with altered consciousness and **seizures**;
  serum sodium **119 mmol/L**; treated with hypertonic saline and critical
  care, discharged neurologically intact. **`[EVIDENCE: swim-ultra]`**
  (case-report tier — n=1 establishes the failure mode, not its incidence;
  pair with Wagner et al. (2012)). Full author list not transcribed.
- **✓ Knechtle B., Chlíbková D., Papadopoulou S., Mantzorou M., Rosemann T.,
  Nikolaidis P.T. (2019)** — "Exercise-Associated Hyponatremia in Endurance
  and Ultra-Endurance Performance - Aspects of Sex, Race Location, Ambient
  Temperature, Sports Discipline, and Length of Performance: A Narrative
  Review" — *Medicina (Kaunas)*, 55(9):537. Narrative review of EAH across
  disciplines with explicit attention to sex and sport. `[ADAPTED:
  general-endurance]`. Same research group as Wagner (2012) — not fully
  independent corroboration.
- **✓ Epstein M. (1992)** — "Renal effects of head-out water immersion in
  humans: a 15-year update" — *Physiological Reviews*, 72(3):563-621.
  Head-out immersion shifts ~700 mL of blood centrally via hydrostatic
  pressure, suppressing vasopressin and the renin-angiotensin-aldosterone
  system and producing diuresis and natriuresis. `[ADAPTED:
  general-endurance]` (human immersion physiology). **Key practical
  consequence: swimmers urinate during immersion, so post-swim body-mass
  loss overestimates sweat loss — including in published swim "sweat rate"
  figures.**

## Race-week preparation: carbohydrate loading & bodywork timing

Curated for `03-periodization.md`'s "Race week" section (this session's
pass). Distinct from the "Fuelling, hydration & hyponatremia" section
above: those citations ground IN-RACE feeding once the swim is underway;
these ground the PRE-race carbohydrate-loading protocol and pre-race
bodywork timing, both verified by direct web search this session.

- **✓ Burke L.M., Hawley J.A., Wong S.H.S., Jeukendrup A.E. (2011)** —
  "Carbohydrates for training and competition" — *Journal of Sports
  Sciences*, 29(sup1):S17-S27. The consensus review behind the now-standard
  pre-race carbohydrate-loading target: 10-12 g/kg body weight/day for
  36-48h before events lasting longer than ~90 minutes, in already
  well-trained athletes. `[ADAPTED: general-endurance]`, Confidence: high —
  title/authors/journal/volume/finding independently confirmed this
  session; not swim-specific, but this is general exercise-physiology
  consensus guidance, not a sport-specific finding.
- **✓ Bussau V.A., Fairchild T.J., Rao A., Steele P., Fournier P.A.
  (2002)** — "Carbohydrate loading in human muscle: an improved 1 day
  protocol" — *European Journal of Applied Physiology*, 87(3):290-295. 8
  endurance-trained athletes; combining physical inactivity with 10
  g/kg/day high-glycemic-index carbohydrate intake raised muscle glycogen
  from 95 to 180 mmol/kg wet mass within a single day, with no depletion
  phase, and two further days of the same diet added no further store.
  `[ADAPTED: general-endurance]`, Confidence: high — the direct evidence
  behind `03-periodization.md`'s "no depletion phase needed for a
  well-trained athlete" framing.
- **✓ Weerapong P., Hume P.A., Kolt G.S. (2005)** — "The Mechanisms of
  Massage and Effects on Performance, Muscle Recovery and Injury
  Prevention" — *Sports Medicine*, 35(3):235-256. Narrative review: massage
  shows little to no evidence of a direct performance benefit, but a
  consistent reduction in perceived soreness/fatigue and psychological
  benefit (lower anxiety/stress, improved mood and perceived recovery).
  `[ADAPTED: general-endurance]`, Confidence: medium (narrative review,
  many sports, not swim-specific) — confirmed by direct web search this
  session.
- **✓ Dakić M., Toskić L., Ilić V., Đurić S., Dopsaj M., Šimenko J.
  (2023)** — "The Effects of Massage Therapy on Sport and Exercise
  Performance: A Systematic Review" — *Sports*, 11(6):110. 114-study
  PRISMA systematic review corroborating Weerapong et al. (2005) with a
  larger, more recent evidence base: massage generally does not affect
  motor abilities (except flexibility), but reduces pain/DOMS and improves
  mood/relaxation/perceived recovery. `[ADAPTED: general-endurance]`,
  Confidence: medium-high (systematic review, many sports) — confirmed by
  direct web search this session.

**⚠ Not independently verified this session:** the specific "schedule
deep/aggressive bodywork 3-5 days before competition, not the final 1-2
days" TIMING rule (`plan.py`'s `BODYWORK_WINDOW_DAYS_OUT`) is widespread
sports-massage-practitioner convention found via general web search
(multiple practitioner/clinic sources agree on the 3-5-day window and the
rationale for avoiding the final 1-2 days), not a citation from any of the
four journal sources above. Treated in `plan.py`/`03-periodization.md` as
**Coach judgment / practitioner convention**, explicitly not tagged
`[EVIDENCE]`/`[ADAPTED]` — see this project's evidence-discipline rule in
`00-conventions.md` for why that distinction matters.

## Energy availability & RED-S/REDs

Curated for `13-reds-energy-availability.md` (2026-07-13 pass;
`library/research-dossiers/2026-07-13-reds-energy-availability.md` is the
raw research input, not itself citable).

- **✓ Loucks A.B., Thuma J.R. (2003)** — "Luteinizing Hormone Pulsatility Is
  Disrupted at a Threshold of Energy Availability in Regularly Menstruating
  Women" — *Journal of Clinical Endocrinology & Metabolism*, 88(1):297-311.
  29 **sedentary** young women, 5-day EA clamp; LH pulsatility disrupted below
  ~30 kcal/kg LBM/day. **Origin of the "30 kcal/kg" number — a 5-day study in
  sedentary women, NOT a validated clinical threshold for trained or older
  athletes.** Do not use as an engine constant or an athlete target.
- **✓ Mountjoy M., Sundgot-Borgen J., Burke L., et al. (2014)** — "The IOC
  consensus statement: beyond the Female Athlete Triad — Relative Energy
  Deficiency in Sport (RED-S)" — *British Journal of Sports Medicine*.
  Consensus opinion, not primary evidence. Page numbers not confirmed.
- **✓ De Souza M.J., Williams N.I., Nattiv A., et al. (2014)** —
  "Misunderstanding the female athlete triad: refuting the IOC consensus
  statement on Relative Energy Deficiency in Sport (RED-S)" — *British Journal
  of Sports Medicine*, 48(20):1461-1465. Formal rebuttal by the Female Athlete
  Triad expert panel. **The disagreement in this field is between senior
  researchers, not fringe voices.**
- **✓ Mountjoy M. et al. (2018)** — "IOC consensus statement on relative
  energy deficiency in sport (RED-S): 2018 update" — *British Journal of
  Sports Medicine*, 52(11):687-697. Consensus opinion; introduced the RED-S CAT.
- **✓ Mountjoy M., Ackerman K.E., Bailey D.M., Burke L.M., Constantini N.,
  Hackney A.C., Heikura I.A., Melin A., Pensgaard A.M., Stellingwerff T.,
  Sundgot-Borgen J.K., Torstveit M.K., Jacobsen A.U., Verhagen E., Budgett R.,
  Engebretsen L., Erdener U. (2023)** — "2023 International Olympic
  Committee's (IOC) consensus statement on Relative Energy Deficiency in Sport
  (REDs)" — *British Journal of Sports Medicine*, 57(17):1073-1097. Current
  consensus; **abandons fixed EA cut-offs** for an adaptable-vs-problematic
  LEA spectrum plus primary/secondary indicators; introduces REDs CAT2.
  Consensus opinion. **COI note:** IOC-convened panel with a research stake in
  the construct.
- **✓ Stellingwerff T., Mountjoy M., McCluskey W.T., Ackerman K.E.,
  Verhagen E., Heikura I.A. (2023)** — "Review of the scientific rationale,
  development and validation of the International Olympic Committee Relative
  Energy Deficiency in Sport Clinical Assessment Tool: V.2 (IOC REDs CAT2)" —
  *British Journal of Sports Medicine*. **Final diagnosis is explicitly
  physician-led** — the citation for this system's refusal to diagnose.
  Volume/pages not confirmed.
- **✓ Burke L.M., Lundy B., Fahrenholtz I.L., Melin A.K. (2018)** — "Pitfalls
  of Conducting and Interpreting Estimates of Energy Availability in
  Free-Living Athletes" — *International Journal of Sport Nutrition and
  Exercise Metabolism*, 28(4):350-363. Field EA estimates are unreliable; no
  standard protocol; error in every term. **Grounds the rule that the engine
  never computes an EA number.**
- **✓ Areta J.L., Taylor H.L., Koehler K. (2021)** — "Low energy availability:
  history, definition and evidence of its endocrine, metabolic and
  physiological effects in prospective studies in females and males" —
  *European Journal of Applied Physiology*, 121(1):1-21. Prospective evidence
  is thin; controlled LEA interventions typically ≤5 days; thresholds
  "debated in females and unknown in males."
- **✓ Jeukendrup A.E., Areta J.L., Van Genechten L., et al. (2024)** — "Does
  Relative Energy Deficiency in Sport (REDs) Syndrome Exist?" — *Sports
  Medicine*, 54(11):2793-2816. The systematic critique: EA unmeasurable in the
  field, ~90% of the literature observational, circular diagnosis, inflated
  prevalence estimates. Proposes a multi-stressor checklist (AHaRC) instead.
  No COI disclosed.
- **✓ Heikura I.A., Uusitalo A.L.T., Stellingwerff T., Bergland D., Mero A.A.,
  Burke L.M. (2018)** — "Low Energy Availability Is Difficult to Assess but
  Outcomes Have Large Impact on Bone Injury Rates in Elite Distance Athletes"
  — *International Journal of Sport Nutrition and Exercise Metabolism*,
  28(4):403-411. 59 elite distance athletes; amenorrheic women ~4.5× bone
  injury prevalence; diagnostic tools disagreed with each other; reproductive
  function was the most reliable marker. `[ADAPTED: running]`.
- **✓ VanHeest J.L., Rodgers C.D., Mahoney C.E., De Souza M.J. (2014)** —
  "Ovarian suppression impairs sport performance in junior elite female
  swimmers" — *Medicine & Science in Sports & Exercise*, 46(1):156-166. 10
  junior elite female swimmers, 12 weeks: ovarian-suppressed group **-9.8%**
  in 400 m velocity vs. **+8.2%** in cyclic swimmers, with suppressed T3.
  `[EVIDENCE: swim]`, Confidence: medium (n=10, ages 15-17, observational).
- **✓ Caldwell H.G., et al. (2024)** — "The whole-body and skeletal muscle
  metabolic response to 14 days of highly controlled low energy availability
  in endurance-trained females" — *The FASEB Journal*. 12 trained women,
  randomised blinded crossover, 14 days at 22.3 vs. 51.9 kcal/kg FFM/day;
  **20-min TT impaired 7.8%, persisting after 3 days of refuelling**; muscle
  glycogen and mitochondrial capacity unchanged. `[ADAPTED:
  general-endurance]`, Confidence: medium-high. **The best causal-design
  evidence in women found in this pass.**
- **✓ Ackerman K.E., Holtzman B., Cooper K.M., et al. (2019)** — "Low energy
  availability surrogates correlate with health and performance consequences
  of Relative Energy Deficiency in Sport" — *British Journal of Sports
  Medicine*, 53(10):628-633. 1,000 female athletes **aged 15-30**;
  **cross-sectional, entirely self-report on both exposure and outcome.**
  Widely cited as strong; it is not. Confidence: low-medium.
- **✓ Gallant T.L., Ong L.F., Wong L., Sparks M., Wilson E., Puglisi J.L.,
  Gerriets V.A. (2025)** — "Low Energy Availability and Relative Energy
  Deficiency in Sport: A Systematic Review and Meta-analysis" — *Sports
  Medicine*, 55(2):325-339. 59 studies, 6,118 athletes; 44.7% classified LEA;
  performance impairments across several domains; illness absence increased;
  injury findings mixed. Meta-analysis of a mostly cross-sectional,
  self-report literature. Confidence: medium.
- **✓ Melin A., Tornberg Å.B., Skouby S., Faber J., Ritz C., Sjödin A.,
  Sundgot-Borgen J. (2014)** — "The LEAF questionnaire: a screening tool for
  the identification of female athletes at risk for the female athlete triad"
  — *British Journal of Sports Medicine*, 48(7):540-545. Original LEAF-Q
  (score ≥8 = at risk); validated in **elite** female athletes.
- **✓ Rogers M.A., et al. (2021)** — "The Utility of the Low Energy
  Availability in Females Questionnaire to Detect Markers Consistent With Low
  Energy Availability-Related Conditions in a Mixed-Sport Cohort" —
  *International Journal of Sport Nutrition and Exercise Metabolism*, 31(5).
  High sensitivity/NPV, **low specificity** — rule-out tool only, **not** a
  diagnostic surrogate. Page range not confirmed.
- **✓ Klein D.J., McClain P., Montemorano V., Santacroce A. (2023)** —
  "Pre-Season Nutritional Intake and Prevalence of Low Energy Availability in
  NCAA Division III Collegiate Swimmers" — *Nutrients*, 15(13):2827. 30
  swimmers; **43% below 30 kcal/kg FFM**; **LEAF-Q failed to discriminate**
  low-EA female swimmers. Authors note BIA over-estimates FFM in athletes,
  which inflates apparent LEA prevalence. `[EVIDENCE: swim]`, Confidence:
  medium. **The only swimmer-specific LEA study found.**
- **✓ Gowers C.R., McManus C.J., Chung H.C., Jones B., Tallent J.,
  Waterworth S.P. (2025)** — "Assessing the risk of low energy availability,
  bone mineral density and psychological strain in endurance athletes" —
  *Journal of the International Society of Sports Nutrition*. 23 female
  (**45±13y**) and 32 male endurance athletes; 77% of women flagged on
  LEAF-Q; only 9% had low lumbar BMD. **Authors explicitly warn
  peri-menopausal symptoms may have artificially inflated LEAF-Q scores.**
  The closest study found to a masters female age band. Confidence: medium.
- **✓ Fahrenholtz I.L., Sjödin A., Benardot D., Tornberg Å.B., Skouby S.,
  Faber J., Sundgot-Borgen J., Melin A.K. (2018)** — "Within-day energy
  deficiency and reproductive function in female endurance athletes" —
  *Scandinavian Journal of Medicine & Science in Sports*, 28(3):1139-1146.
  25 elite female endurance athletes with **matched 24-h EA**; those with
  menstrual dysfunction spent more of the day in deficit. Timing, not just
  daily total. `[ADAPTED: general-endurance]`, Confidence: medium.
- **✓ Gómez-Bruton A., Gónzalez-Agüero A., Gómez-Cabello A., Casajús J.A.,
  Vicente-Rodríguez G. (2013)** — "Is Bone Tissue Really Affected by Swimming?
  A Systematic Review" — *PLOS ONE*, 8(8):e70119. 64 studies: swimmers' BMD is
  **lower than high-impact athletes and similar to sedentary controls**.
  `[EVIDENCE: swim]`, Confidence: high. **Swimming is not osteogenic.**
- **✓ Gómez-Bruton A., Montero-Marín J., González-Agüero A., Gómez-Cabello A.,
  García-Campayo J., Moreno L.A., Casajús J.A., Vicente-Rodríguez G. (2018)**
  — "Swimming and peak bone mineral density: A systematic review and
  meta-analysis" — *Journal of Sports Sciences*, 36(4):365-377. Quantitative
  confirmation of the above in 18-30y adults. `[EVIDENCE: swim]`.
- **✓ Hutson M.J., O'Donnell E., Brooke-Wavell K., Sale C., Blagrove R.C.
  (2021)** — "Effects of Low Energy Availability on Bone Health in Endurance
  Athletes and High-Impact Exercise as A Potential Countermeasure: A Narrative
  Review" — *Sports Medicine*, 51(3):391-403. High-impact loading is osteogenic
  and **energy-cheap**; rarely used in endurance athletes. Narrative review —
  the countermeasure is a **proposal**, not a completed trial. `[ADAPTED:
  general-endurance]`, Confidence: medium.
- **✓ Cialdella-Kam L., Guebels C.P., Maddalozzo G.F., Manore M.M. (2014)** —
  "Dietary Intervention Restored Menses in Female Athletes with
  Exercise-Associated Menstrual Dysfunction with Limited Impact on Bone and
  Muscle Health" — *Nutrients*, 6(8). **+360 kcal/day for 6 months**: menses
  restored in 7/8 (mean 2.6 months); **bone and muscle outcomes barely moved.**
  n=8, uncontrolled. `[ADAPTED: general-endurance]`, Confidence: low-medium.
- **✓ Kuikman M.A., Mountjoy M., Stellingwerff T., Burr J.F. (2021)** — "A
  Review of Nonpharmacological Strategies in the Treatment of Relative Energy
  Deficiency in Sport" — *International Journal of Sport Nutrition and Exercise
  Metabolism*, 31(3):268-275. Treatment levers: raise energy intake, address
  low **carbohydrate** availability specifically, fix within-day deficit
  windows, bone-building nutrients, mechanical loading, reduce psychogenic
  stress. Narrative review; a published Commentary in Response contests it.
  **Treatment is a clinician's call, not this system's.**
- **✓ Grigg M.J., Thake C.D., Allgrove J.E., King J.A., Thackray A.E.,
  Stensel D.J., Owen A., Broom D.R. (2023)** — "Influence of water-based
  exercise on energy intake, appetite, and appetite-related hormones in adults:
  A systematic review and meta-analysis" — *Appetite*, 180:106375. 8 acute
  studies: water-based exercise does **not** suppress intake vs. land-based and
  *increases* it vs. rest; **cold water (18-20°C) increases intake more than
  neutral water**. `[ADAPTED: general-endurance]`, Confidence: medium.
  **Refutes the "swimming suppresses appetite" assumption.**
- **✓ White L.J., Dressendorfer R.H., Holland E., McCoy S.C., Ferguson M.A.
  (2005)** — "Increased caloric intake soon after exercise in cold water" —
  *International Journal of Sport Nutrition and Exercise Metabolism*,
  15(1):38-47. 11 **men**, submerged cycle ergometer, 20°C vs. 33°C water;
  post-exercise intake ~41-44% higher after cold. Confidence: low-medium for
  transfer (male, cycling, single acute bout).
- **✓ Henninger K., Pritchett K., Brooke K., Dambacher L. (2024)** — "Low
  Energy Availability, Disordered Eating, Exercise Dependence, and Fueling
  Strategies in Trail Runners" — *International Journal of Exercise Science*,
  16(2):1471-1486. 1,955 trail/ultra runners, **ages 18-40**; 43% at LEA risk;
  87.3% exercise-dependence symptoms. Self-report survey, cross-sectional.
  `[ADAPTED: running]`, Confidence: low-medium — **prevalence context only.**
- **✓ Sterringer T., Larson-Meyer D.E. (2022)** — "RMR Ratio as a Surrogate
  Marker for Low Energy Availability" — *Current Nutrition Reports*,
  11:263-272. Promising but unstandardised; misses milder deficiency;
  complementary measure only.
- **✓ Espinar S., Martin-Olmedo J.J., Rueda-Córdoba M., Prado-Nóvoa O.,
  Contreras C., Martínez-Sanz J.M., Jurado-Fasoli L. (2025)** — "RMR and RMR
  ratio are not related to energy availability in elite and pre-elite athletes"
  — *Applied Physiology, Nutrition, and Metabolism*, 50. 49 athletes; **no
  association** between EA and RMR or RMR-ratio. Confidence: medium.
- **✓ Charlton B.T., Forsyth S., Clarke D.C. (2022)** — "Low Energy
  Availability and Relative Energy Deficiency in Sport: What Coaches Should
  Know" — *International Journal of Sports Science & Coaching*, 17(2):445-460.
  Practitioner review; coach's role is **recognise and refer**. As few as 15%
  of coaches are aware of the Triad. Educational, **not** primary evidence.
- **~ Tegg N.L., et al. (2024)** — "Impact of Secondary Amenorrhea on
  Cardiovascular Disease Risk in Physically Active Women: A Systematic Review
  and Meta-Analysis" — *Journal of the American Heart Association*.
  **Full author list NOT confirmed (full text 403'd); verify before relying
  on it.** Physically active women with secondary amenorrhea: lower estradiol,
  lower flow-mediated dilation, **lower resting HR**, lower BP, worse lipids —
  FHA may obviate the cardiovascular benefit of exercise. **Load-bearing for
  the RHR-confound claim in `13-reds-energy-availability.md`; must be upgraded
  to ✓ before that claim leaves `UNREVIEWED`.**

## Injury & training load

- **✓ Hibberd E.E., Oyama S., Spang J.T., Prentice W.E., Myers J.B.
  (2012)** — "Effect of a 6-Week Strengthening Program on Shoulder and
  Scapular-Stabilizer Strength and Scapular Kinematics in Division I
  Collegiate Swimmers" — *Journal of Sport Rehabilitation*, 21(3):253-265.
  Resistance-tubing program, 3x/week/6wk (Ts, Ys, Ws, IR/ER at 90°
  abduction, scapular punches, low rows, shoulder flexion + stretches).
  Shoulder-extension/IR strength increased across all subjects; no
  significant *between-group* difference — small n, not powered as an
  injury-incidence trial.
- **✓ Manske R.C., Lewis S., Wolff S., Smith B. (2015)** — "Effects of a
  Dry-Land Strengthening Program in Competitive Adolescent Swimmers" —
  *International Journal of Sports Physical Therapy*, 10(6):858-867. Five
  resistance-band movements (flexors, abductors, extensors, internal/
  external rotators), 2 sets x 15 reps, 2-3x/week/12wk, self-regulated
  band load (RPE 6-10). Significantly greater external-rotation-strength
  gain (23% vs. 11%, p=0.013); other muscle groups not significant between
  groups; shoulder soreness **not** significantly different between groups
  over 12 weeks.
- **✓ Tavares N., Vilas-Boas J.P., Castro M.A. (2025)** — "Effect of
  Preventive Exercise Programs for Swimmer's Shoulder Injury on Rotator
  Cuff Torque and Balance in Competitive Swimmers: A Randomized Controlled
  Trial" — *Healthcare (Basel)*, 13(5):538. Blinded 3-arm parallel RCT
  (weights / elastic band / sham), swimmers 16-35. Five exercises (IR/ER
  at 90° abduction, scapular punches, Ts, Ys), 2 sets x 10 reps at ~75%
  1RM (reassessed at 6 weeks), 5s-concentric/5s-eccentric tempo, twice
  weekly for 12 weeks. Both intervention arms largely preserved
  rotator-cuff peak torque and kept less conventional/functional imbalance
  than sham across a competitive season. The strongest single citation
  here — recent, blinded RCT, exact population, twice-weekly frequency
  matching the engine's `STRENGTH_SESSIONS_PER_WEEK`.
  **Correction (2026-07-28):** these three entries replace a prior
  generic "Dry-land shoulder-strengthening RCTs in competitive swimmers"
  line that read "reduced shoulder pain / injury incidence." That
  overstated what these trials individually show — Hibberd found no
  between-group strength difference, and Manske found soreness not
  significantly different between groups. The supported claim is
  rotator-cuff strength/balance improvement and in-season imbalance
  prevention; injury/pain-incidence reduction is a weaker, mixed
  downstream inference. This is the evidence behind the engine's 2x/week
  strength sessions (frequency corroborated independently by Tavares and
  Manske above). See `07-strength-dryland.md` for the fuller programming
  detail and `research-dossiers/2026-07-28-strength-programming.md`.
- **✓ Mujika I., Padilla S. (2000)** — "Detraining: Loss of
  Training-Induced Physiological and Performance Adaptations. Part I:
  Short Term Insufficient Training Stimulus" — *Sports Medicine*,
  30(2):79-87; **and Part II: Long Term Insufficient Training Stimulus** —
  *Sports Medicine*, 30(3):145-154. Canonical two-part detraining review:
  short-term (<4wk) insufficient stimulus already erodes some adaptations;
  long-term (>4wk) detraining markedly reduces VO2max and
  muscular/metabolic adaptations. `[ADAPTED: general-endurance]` — frames
  why a returning-from-layoff lifter starts below prior capacity; does
  **not** itself prescribe a return-to-training ramp (see
  `07-strength-dryland.md`). Not to be confused with Mujika & Padilla
  (2003) above, a different pair of papers on tapering, not detraining.
- **✓⚠ Feijen S. et al. (2021)** — "Prediction of Shoulder Pain in Youth
  Competitive Swimmers" — *American Journal of Sports Medicine*. Acute:chronic
  workload ratio associated with shoulder pain, odds ratio ~4.31 — but in
  **youth** swimmers, with a wide confidence interval whose lower bound sits
  at ~1.0 (marginal significance). ACWR methodology is broadly criticized;
  treat as weak evidence.
- **✓ Frandsen et al. (2025), Garmin-RunSafe running-health cohort** — "How much running is too much?
  Identifying high-risk running sessions in a 5200-person cohort study" —
  *British Journal of Sports Medicine* (2025/26). Injury risk rose when a
  single session exceeded ~10% of the longest run in the prior 30 days;
  week-to-week ratio and ACWR were weak predictors.
  `[ADAPTED: running]` — most relevant to long-swim progression.
  Confidence: medium. Test: flag any single long swim that exceeds the
  athlete's longest swim of the prior 30 days by >10%.
- **✓ Buist et al. (2008)** — RCT finding no injury-rate difference from a
  graded "10% rule" program vs a faster progression; supported by systematic
  reviews concluding no evidence backs the 10% rule. Corrects the common
  misconception that the 10% rule is research-based (it originates from 1980s
  running lore).
- **✓⚠ Thomas L., Mujika I., Busso T. (2008)** — "A model study of optimal
  training reduction during pre-event taper in elite swimmers" — *Journal
  of Sports Sciences*, 26(6):643-652. Citation itself (author/year/journal/
  volume/pages) verified real by direct web search this session. The
  specific numbers commonly attributed to it — a ~33±16 day optimal taper
  duration and a ~19-day measured fatigue time constant in elite swimmers
  training 45-50 km/week — are sourced only from a secondary-source summary
  found this session, **not** confirmed by reading the paper's own primary
  text (currently paywalled/inaccessible). Treat the citation as solid and
  the attached numbers as unconfirmed pending direct access to the source.
  `[ADAPTED: cycling]` context: `engine/swim_coach/load.py`'s
  `CTL_TIME_CONSTANT_DAYS = 42` / `ATL_TIME_CONSTANT_DAYS = 7` (Banister
  CTL/ATL/TSB model) use the standard cycling/TrainingPeaks convention, not
  this paper's reported swim-specific ~19-day figure — see
  `03-periodization.md`'s "CTL / ATL / TSB" section for the same caveat and
  the flagged practical consequence (ATL may clear fatigue signal too fast
  in the current model). Confidence: low (number), the citation itself:
  high. Test: revisit both the constant and this entry once the primary
  text is directly accessible.
- **✓ Foster C., Florhaug J.A., Franklin J., Gottschall L., Hrovatin L.A.,
  Parker S., Doleshal P., Dodge C. (2001)** — "A New Approach to
  Monitoring Exercise Training" — *Journal of Strength and Conditioning
  Research*, 15(1):109-115. The originating session-RPE (sRPE) paper:
  validated a single global 0-10 post-exercise rating (a modified Borg
  CR-10 category-ratio scale, verbal anchors 0=Rest/Nothing at all through
  10=Maximal, with 6/8/9 left unanchored) multiplied by session duration
  against an objective heart-rate-based training-impulse standard, across
  cycle ergometry and basketball — a consistent relationship across both
  modes, not itself a swim-specific validation. Verified by direct web
  search this session (title/authors/journal/volume/issue/pages
  confirmed via PubMed, the journal's own listing, and independent
  citation indexes). `[ADAPTED: general-endurance]`, Confidence: high —
  this is the foundational sRPE-method paper the swim-specific validity
  study below (Wallace, Slattery & Coutts 2009) and reliability review
  (Haddad et al. 2017) both build on. Grounds `19-srpe-protocol.md` (the
  survey instrument: scale, anchors, single global question) as distinct
  from this list's existing sRPE entries below, which ground the swim
  load *formula*'s validity/reliability rather than the instrument itself.
- **✓ Wallace L.K., Slattery K.M., Coutts A.J. (2009)** — "The Ecological
  Validity and Application of the Session-RPE Method for Quantifying
  Training Loads in Swimming" — *Journal of Strength and Conditioning
  Research*, 23(1):33-38. 12 well-trained swimmers, 20 training sessions
  each: session-RPE tracked heart-rate-based training-impulse and distance
  criterion measures well; athlete/coach sRPE agreement was also checked.
- **✓ Arney B.E., Glover R., Fusco A., Cortis C., de Koning J.J.,
  van Erp T., Jaime S., Mikat R.P., Porcari J.P., Foster C. (2019)** —
  "Comparison of Rating of Perceived Exertion Scales During Incremental and
  Interval Exercise" — *Kinesiology*, 51(2):150-157. Full primary text
  fetched and read directly this session (not just a search snippet). 14
  well-trained non-athletes, cycle-ergometer incremental tests plus
  easy/moderate/hard 30-min interval sessions: BORG-CR10 correlated
  "very largely" with %heart-rate-reserve during incremental exercise
  (r=.87, R²=.75, SEE=14.9%) and interval exercise (r=.84, R²=.70,
  SEE=11.6%). Their Table 2 gives real descriptive (CR-10, %HRR) pairs
  across the three interval intensities: (3.1, 63.8%), (6.5, 90.0%), (8.9,
  97.4%). The paper does **not** publish a full-range CR-10-to-%HRR
  regression equation with coefficients (its own quadratic regression
  equations interconvert BORG-RPE 6-20 and BORG-CR10 against each other,
  not either scale against %HRR) — a least-squares line fit to Table 2's
  own three points extrapolates to a physiologically nonsensical ~47% %HRR
  at CR-10=0, confirming the three points don't safely extrapolate to the
  low end of the scale. `[ADAPTED: general-endurance]` (cycle-ergometer
  subjects, not swim-specific). **Confidence: low-medium** — corroborates
  that CR-10 and %HRR are strongly, monotonically related, without pinning
  down a precise universal conversion. Grounds `engine/swim_coach/load.py`'s
  `_srpe_via_hrr_normalization` (see `15-tiered-session-load.md`'s Tier 1
  section) — the honest evidentiary basis for estimating %HRR from RPE
  when no personal regression exists yet for this athlete.
  `[EVIDENCE: swim]`, Confidence: medium-high — verified by title/author/
  journal/volume/pages search this session, summary only (full text not
  fetched). This is swim-specific support for sRPE's **validity** as a
  training-load measure specifically — see the Haddad et al. (2017) entry
  immediately below for the separate, more mixed question of sRPE
  **reliability**, which has no equivalent swim-specific study.
- **✓ Haddad M., Stylianides G., Djaoui L., Dellal A., Chamari K.
  (2017)** — "Session-RPE Method for Training Load Monitoring: Validity,
  Ecological Usefulness, and Influencing Factors" — *Frontiers in
  Neuroscience*, 11:612. Review of the session-RPE literature; its own
  reliability table (ICC across the reviewed studies) reports values
  ranging from ~0.55 (Scott et al. 2013, Australian football, short
  intermittent-running bouts — "fair," borderline "poor") up to ~0.95
  (resistance-training/basketball/karate protocols — "excellent") —
  i.e. session-RPE reliability is real but context/protocol-dependent,
  markedly more mixed than its validity evidence. `[ADAPTED:
  general-endurance/multi-sport]`, Confidence: medium (review-level
  synthesis, verified by title/author/journal search this session; the
  underlying ICC table read via a fetched summary, not independently
  recomputed from each cited study). No swim-specific *reliability* number
  was found this session — only the swim-specific *validity* study above
  (Wallace, Slattery & Coutts 2009) — a real, flagged gap, not filled in
  with an assumed figure. Grounds `03-periodization.md`'s "RHR/HRV baseline
  deviation" section's rationale for treating physiologically-measured
  `resting_hr`/`hrv` as an independent corroborating signal alongside
  sRPE-derived `ctl_atl_tsb`, rather than trusting sRPE-derived load alone.
- **✓ Banister E.W. (1991)** — "Modeling Elite Athletic Performance" — in
  *Physiological Testing of Elite Athletes* (Green H.J., McDougall J.D.,
  Wenger H.A., eds), Human Kinetics, Champaign IL, pp. 403-424. The
  original TRIMP (TRaining IMPulse) heart-rate-reserve exponential
  weighting formula, derived separately for men and women from each
  group's own blood-lactate profile as exercise intensity rises: `weight =
  0.64 * e^(1.92 * HRR_fraction)` for men, `0.86 * e^(1.67 * HRR_fraction)`
  for women. Verified by direct web search this session (title/authors/
  publisher/pages confirmed). `[ADAPTED: general-endurance]` — not
  swim-specific; predates sRPE as the field's own original heart-rate-based
  training-load method. **⚠ Get this right:** several popular training-log/
  calculator sites reproduce this with the MALE 0.64 coefficient applied to
  both sexes and only the exponent swapped for women — that does **not**
  match this primary source; the coefficient AND exponent both differ by
  sex. Used by `engine/swim_coach/load.py`'s tier-2 (HR-based TRIMP)
  session-load fallback, for RPE-less workouts with logged HR telemetry —
  see `03-periodization.md`'s "Tiered session load" section.
- **✓ Morton R.H., Fitz-Clarke J.R., Banister E.W. (1990)** — "Modeling
  human performance in running" — *Journal of Applied Physiology*,
  69(3):1171-1177. Corroborating source for the Banister (1991) TRIMP
  entry above — same exponential heart-rate-reserve weighting family,
  applied to running, same lead author. Verified by direct web search this
  session.
- **~ Ausland Å., Kelemen B., Seiler S. (2026)** — "An Exploratory Study of
  Maximal Heart Rate Determination in Endurance Athletes: Laboratory
  Testing Versus Field Based" — *Frontiers in Sports and Active Living*,
  8:1806303. Found real athlete-reported field-effort HRmax exceeded
  standard age-based formulas (Fox 220-age, Tanaka 208-0.7*age) by ~5-6 bpm
  on average, supporting field-observed HR data over generic formulas.
  Verified by direct fetch this session (authors/journal/volume/article-ID/
  date confirmed) but marked `~` here because it's cited as corroborating
  context for a related-but-distinct practice, not an exact match: it
  compares self-reported *maximal-effort* HR against lab tests/formulas,
  while `engine/swim_coach/load.py`'s `estimate_hr_max` uses "highest
  incidentally observed HR across ordinary training sessions" (no
  standardized max-effort test) — a practitioner convention this paper
  supports in spirit, not one it directly tested. PROVISIONAL, not
  `[EVIDENCE]`.
- **✓ Allen H., Coggan A. (2010)** — *Training and Racing with a Power
  Meter* (2nd ed.), VeloPress. Originating practitioner text for
  cycling Training Stress Score (TSS) and Intensity Factor (IF): `TSS =
  duration_hours * IF^2 * 100`, `IF = Normalized Power / FTP` (1 hour at
  FTP = TSS 100). A practitioner/coaching text, not a peer-reviewed
  journal source — same footing as this project's other TrainingPeaks/
  cycling-convention citations (`CTL_TIME_CONSTANT_DAYS`/
  `ATL_TIME_CONSTANT_DAYS`, Thomas/Mujika/Busso 2008 entry above).
  `[ADAPTED: cycling]`. TrainingPeaks' own swim-specific documentation
  ("Calculating Swimming TSS Score," confirmed by direct fetch this
  session) cubes the intensity factor instead of squaring it for swimming
  specifically, with a stated physical rationale (water resistance scales
  stress faster than air resistance does for running) — used as
  `engine/swim_coach/load.py`'s tier-3 (swim pace-based intensity)
  session-load fallback: `IF = css_pace_s_per_100m / avg_pace_s_per_100m`,
  `swim_tss = duration_hours * IF^3 * 100`. Confidence: medium (a
  widely-used practitioner convention with a stated physical rationale,
  not an independently validated exponent) — see `03-periodization.md`'s
  "Tiered session load" section for the full test/revisit note.

### Shoulder rehab and return-to-swim (grounds `21-shoulder-health-and-load.md`)

Triggered by a real acute shoulder injury this session; all verified by
direct web search/fetch, not recalled from training data alone.

- **✓ Desmeules F., Roy J.S., Lafrance S., Charron M., Dubé M.O., Dupuis
  F., Beneciuk J.M., Grimes J., Kim H.M., Lamontagne M., McCreesh K.,
  Shanley E., Vukobrat T., Michener L.A. (2025)** — "Rotator Cuff
  Tendinopathy Diagnosis, Nonsurgical Medical Care, and Rehabilitation: A
  Clinical Practice Guideline" — *Journal of Orthopaedic & Sports Physical
  Therapy*, 55(4):235-274. Full bibliographic record confirmed via Europe
  PMC (publisher page returned 403 to automated fetch) — title, all 14
  authors, journal, year, volume, issue, page range, DOI, and PMID all
  matched. Full text paywalled — no specific graded recommendation is
  quoted anywhere in this library from this source, only its existence and
  scope. `[ADAPTED: general-endurance]` Confidence: medium.
- **✓ Wilk K.E., Bagwell M.S., Davies G.J., Arrigo C.A. (2020)** — "Return
  to Sport Participation Criteria Following Shoulder Injury: A Clinical
  Commentary" — *International Journal of Sports Physical Therapy*,
  15(4):624-642. Full record confirmed via Europe PMC. Core argument:
  return-to-sport is a sequential, criterion-based process (pain-free
  active ROM, strength symmetry vs. the uninjured side, sport-specific
  endurance/power, graded symptom-free re-exposure, psychological
  readiness); overhead/microtrauma athletes need different testing than
  macrotraumatic injuries. `[ADAPTED: general-endurance]` Confidence:
  medium.
- **✓ Page M.J., Green S., McBain B., Surace S.J., Deitch J., Lyttle N.,
  Mrocki M.A., Buchbinder R. (2016)** — "Manual therapy and exercise for
  rotator cuff disease" — *Cochrane Database of Systematic Reviews*, Issue
  6, CD012224. 60 pooled trials (3,620 participants), though only 10
  addressed the main comparisons; the single placebo-controlled trial
  found no clinically meaningful pain/function difference vs. placebo,
  with more (mild, short-lived) adverse events in the treatment group.
  `[ADAPTED: general-endurance]` Confidence: low-medium — a genuinely
  conflicting evidence area, see the Yeun entries below for the
  countervailing (lower-quality) positive signal.
- **✓ Yeun Y.R. (2017)** — "Effectiveness of massage therapy for shoulder
  pain: a systematic review and meta-analysis" — *Journal of Physical
  Therapy Science*, 29(5):936-940; **and** "Effectiveness of massage
  therapy on the range of motion of the shoulder: a systematic review and
  meta-analysis" — *Journal of Physical Therapy Science*, 29(2):365-369.
  Pooled small studies (15/635 participants; 7/237 participants), mostly
  active/no-treatment comparators (not placebo-controlled): short-term
  pain reduction (SMD -1.08) and ROM gains. Both confirmed via journal
  record this session. `[ADAPTED: general-endurance]` Confidence:
  low-medium — see the Page et al. Cochrane entry above; the two results
  together are the honest, conflicting picture, not a single verdict.
- **✓ Page M.J., Green S., Mrocki M.A., Surace S.J., Deitch J., McBain B.,
  Lyttle N., Buchbinder R. (2016)** — "Electrotherapy modalities for
  rotator cuff disease" — *Cochrane Database of Systematic Reviews*, Issue
  6, CD012225. 47 RCTs (2,388 participants); on TENS specifically: "we are
  uncertain whether TENS is superior to placebo." `[ADAPTED:
  general-endurance]` Confidence: low-medium.
- **✓ Johnson M.I., Paley C.A., Jones G., Mulvey M.R., Wittkopf P.G.
  (2022)** — "Efficacy and safety of transcutaneous electrical nerve
  stimulation (TENS) for acute and chronic pain in adults: a systematic
  review and meta-analysis of 381 studies (the meta-TENS study)" — *BMJ
  Open*, 12(2):e051073. 381 RCTs, 24,532 participants: moderate-certainty
  evidence pain intensity is lower during/immediately after TENS vs.
  placebo (SMD -0.96). Confirmed via BMJ Open + PubMed record.
  `[ADAPTED: general-endurance]` Confidence: low-medium — pain-agnostic
  (not shoulder-specific), and see the Page et al. CD012225 entry above
  for the shoulder-specific "uncertain" finding these two must be read
  together with, not in isolation.
- **~ Two isometric-exercise-in-tendinopathy systematic reviews (2020,
  PMID 32818059; 2026, PMID 42203537)** — both located via live search,
  PubMed/PMC records confirmed, abstract-level read only (not full text).
  Cited only for the limiting claim that pain-guided isometrics are not
  established as superior to isotonic exercise for pain — a popular
  practice with a mixed evidence record, not an established analgesic
  claim. `[ADAPTED: general-endurance]` Confidence: low. Marked `~`
  (record-confirmed, not fully read) rather than `✓`.

### Kettlebell exercise selection & masters strength (grounds `34-kettlebell-strength-programming.md`)

Dossier: `research-dossiers/2026-09-23-strength-kettlebell.md`. Extends
`07` — no swim-specific kettlebell source exists.

- **✓ Lyons B.C. et al. (2017)** — "EMG Comparison of Muscle Activation Across Three Kettlebell Exercises" — *J Strength Cond Res*. Grounds `34`.
- **✓ Zebis M.K. et al. (2013)** — "Kettlebell swing targets semitendinosus, supine leg curl targets biceps femoris" — *Br J Sports Med*. Grounds `34`.
- **✓ St-Onge E. et al. (2018)** — "Shoulder muscle activities during individual stages of the Turkish Get-Up" — *J Bodyw Mov Ther*, 23(1):23-31. Grounds `34`.
- **✓ Ellestad S.H. et al. (2024)** — "Muscle Activation During the Loaded Carry Movement Pattern" — *Int J Exerc Sci*. Grounds `34`.
- **✓ Hogan C. et al. (2021)** — "Scapular Dyskinesis Is Not an Isolated Risk Factor for Shoulder Injury" — *Am J Sports Med*. Grounds `34`.
- **✓ Watson S.L. et al. (2018)** — "LIFTMOR: High-Intensity Resistance/Impact Training and BMD in Postmenopausal Women" — *J Bone Miner Res*. Grounds `34`.
- **✓ Zhou Y. et al. (2026)** — "Resistance training on muscle mass, strength, and function in older women with sarcopenia" — *Front Public Health*, 13:1735899. Grounds `34`.
- **✓ Wilson J.M. et al. (2012)** — "Concurrent Training: Interference of Aerobic and Resistance Exercises" — *J Strength Cond Res*. Grounds `34`.
- **✓ Schumann M. et al. (2022)** — "Compatibility of Concurrent Aerobic/Strength Training for Muscle Size and Function" — *Sports Medicine*. Grounds `34`.
- **✓ Huiberts R.O. et al. (2024)** — "Concurrent Strength and Endurance Training: Impact of Sex and Training Status" — *Sports Medicine*. Grounds `34`.
- **✓ Vikmoen O., Rønnestad B.R. et al. (2016-2017)** — 3 trials, heavy strength training & endurance economy in trained women (*Scand J Med Sci Sports* 2016; *PLOS ONE* 2016; *Physiol Rep* 2017). Grounds `34`.

### Return from a layoff (grounds `35-return-from-layoff.md`)

Dossier: `research-dossiers/2026-09-23-return-from-layoff.md`. Reuses
`Mujika & Padilla (2000)` above.

- **✓ Chen Y.T. et al. (2022)** — "Two Weeks of Detraining Reduces Cardiopulmonary Function and Muscular Fitness" — *Eur J Sport Sci*. Grounds `35`.
- **✓ Almquist N.W. et al. (2020)** — "Effects of Including Sprints in One Weekly Low-Intensity Training Session During the Transition Period of Elite Cyclists" — *Front Physiol*, 11:1000. Grounds `35`.
- **✓ Rønnestad B.R., Askestad A., Hansen J. (2014)** — "HIT Maintains Performance During the Transition Period and Improves Next Season Performance in Well-Trained Cyclists" — *Eur J Appl Physiol*, 114(9):1831-1839. Grounds `35`.
- **✓ Sanders D. et al. (2017)** — "Methods of Monitoring Training Load and Their Relationships to Changes in Fitness and Performance in Competitive Road Cyclists" — *Int J Sports Physiol Perform*, 12(5):668-675. Grounds `35`.
- **✓ Burtscher J. et al. (2022)** — "Cardiorespiratory Fitness Loss in Aging Masters Endurance Athletes" — *Int J Environ Res Public Health*. Grounds `35`.
- **✓ Głyk W. et al. (2022)** — "12-Week Detraining: Physical Capacity, Power, Speed in Elite Swimmers" — *Int J Environ Res Public Health*. Grounds `35`.
- **✓ Tsalis G., Mougios V. (2022)** — "Training-Volume Reduction (COVID-19) and Performance in 100m/400m Freestyle" — *Sports*. Grounds `35`.
- **✓ Encarnação I.G.A. et al. (2022)** — "Detraining Effects on Strength and Hypertrophy" — *Muscles*. Grounds `35`.
- **✓ Grgic J. (2022)** — "Resistance Training Cessation, Muscle Size in Older Adults" — *Int J Environ Res Public Health*. Grounds `35`.
- **✓ Blocquiaux S. et al. (2020)** — "Training, Detraining, Retraining: Strength, Power, Myonuclei in Older Men" — *Exp Gerontol*. Grounds `35`.
- **✓ Bruusgaard J.C. et al. (2010)** — "Myonuclei Acquired by Overload Exercise Are Not Lost on Detraining" — *PNAS*. Grounds `35` (rodent study).
- **✓ Psilander N. et al. (2019)** — "Training, Detraining, Retraining: Strength, Hypertrophy, Myonuclear Number" — *J Appl Physiol*. Grounds `35`.
- **✓ Snijders T. et al. (2020)** — "Concept of Skeletal Muscle Memory: Animal and Human Studies" — *Acta Physiol*. Grounds `35`.
- **✓ Rahmati M. et al. (2022)** — "Myonuclear Permanence in Skeletal Muscle Memory" — *J Cachexia Sarcopenia Muscle*. Grounds `35`.
- **✓ O'Connor F.G. et al. (2008)** — "Return to Activity After Exertional Rhabdomyolysis" — *Curr Sports Med Rep*. Grounds `35`.
- **✓ Tietze D.C., Borchers J. (2014)** — "Exertional Rhabdomyolysis in the Athlete" — *Sports Health*. Grounds `35`.

## Cross-training load standardization (no-RPE/no-HR case)

Curated for `20-cross-train-load-standardization.md`'s research pass:
whether `engine/swim_coach/load.py`'s uniform `DURATION_ONLY_ASSUMED_INTENSITY`
duration-only fallback should be split per cross-train activity type. Verdict:
no rigorous standard exists for this specific zero-signal case; see that file
for the full reasoning. Haddad et al. (2017) is already cited above in
"Injury & training load" and re-used here, not duplicated.

- **✓ Foster C., Florhaug J.A., Franklin J., et al. (2001)** — "A New
  Approach to Monitoring Exercise Training" — *Journal of Strength and
  Conditioning Research*, 15(1):109-115. The original session-RPE (sRPE)
  paper: defines training load as `duration * RPE`, assuming an RPE value
  exists to multiply against — silent on what to assume when it doesn't.
  Verified by direct web search this session (title/authors/journal/volume/
  pages confirmed). `[ADAPTED: general-endurance/multi-sport]`.
- **✓ Impellizzeri F.M., Rampinini E., Coutts A.J., Sassi A., Marcora S.M.
  (2003)** — "Validity of the session-RPE method for determining training
  load in team sport athletes" — *Journal of Science and Medicine in
  Sport*, 6(4):525. Validates sRPE against HR-based training-load measures
  in soccer players; both signals are collected throughout, not addressing
  the zero-signal case. Verified by direct web search this session.
  `[ADAPTED: general-endurance/multi-sport]`.
- **✓ Borges T.O., Bullock N., Duff C., Coutts A.J. (2014)** — "Methods for
  Quantifying Training in Sprint Kayak" — *Journal of Strength and
  Conditioning Research*, 28(2):474-482. The one paddling/kayak-specific
  paper found; confirms sRPE/TRIMP validity for kayak training when
  actually collected, with no assumed-default guidance for when it isn't.
  Verified by direct web search this session. `[ADAPTED:
  general-endurance/multi-sport]`.
- **✓ Epp-Stobbe A., Tsai M-C., Klimstra M. (2022)** — "Comparison of
  Imputation Methods for Missing Rate of Perceived Exertion Data in Rugby"
  — *Machine Learning and Knowledge Extraction*, 4(4):41. The closest real
  analog to this project's zero-signal question: tested several imputation
  methods against real missing-RPE rugby data. Team-mean/fixed-value
  substitution — the closest real-world approach to a flat per-modality
  constant — was the **least accurate** method tested; individualized
  historical-data models won instead. Verified by direct web search this
  session (also cross-checked via Crossref). `[ADAPTED:
  general-endurance/multi-sport]`.
- **✓ Epp-Stobbe A., Tsai M-C., Klimstra M. (2025)** — "Rugby Sevens sRPE
  Workload Imputation Using Objective Models of Measurement" — *Applied
  Sciences*, 15(12):6520. Follow-up to the 2022 paper above; still requires
  objective sensor-data model inputs, so it doesn't extend to (or solve)
  the zero-data case this project has. Verified by direct web search this
  session. `[ADAPTED: general-endurance/multi-sport]`.
- **✓ Ainsworth B.E., Haskell W.L., Herrmann S.D., et al. (2011)** — "2011
  Compendium of Physical Activities" — *Medicine & Science in Sports &
  Exercise*, 43(8):1575-1581. Real, authoritative MET (metabolic
  equivalent) reference table — but explicitly **not fit for purpose**
  here: METs are the absolute energy cost of an activity at a *specified*
  pace/intensity, not a relative perceived-intensity rating for an
  unspecified-pace generic session; no validated MET-to-RPE conversion
  exists for that case. Verified by direct web search this session.
  `[ADAPTED: general-endurance/multi-sport]`.

**Practical-platform check (not a journal citation, no URL retained — see
`00-conventions.md`'s citation discipline):** TrainingPeaks' own Training
Stress Score documentation (the same practitioner source cited above for
the swim-specific cubed-IF adaptation) was checked directly for this
question and confirms their methodology requires at least one of power,
pace, HR, or RPE to compute a TSS value — no fallback is defined for the
all-missing case. Garmin/Firstbeat's EPOC-based Training Load documentation
and technical write-ups were also checked directly (industry-practice tier,
weaker rigor than the peer-reviewed sources above) and confirm their system
degrades or omits the load estimate rather than substituting a per-activity
assumed value when HR is absent. Both real commercial platforms made the
same choice this project already made independently — give a real number
when possible, or openly decline to estimate, rather than guessing a
modality-specific constant.

## Cross-discipline endurance (cycling / running / triathlon)

- **✓ Pereira L.A., Zmijewski P., Golas A., Kotula K., McGuigan M.R., Loturco
  I. (2025)** — "Priming Exercises and Their Potential Impact on Speed and
  Power Performance: A Narrative Review" — *Journal of Human Kinetics*,
  98:153-168. Verified by web search (title/authors/journal/volume/pages
  confirmed) Build E (`race-week-content-refinement`) session. Priming
  exercise -- a brief, non-fatiguing high-intensity bout roughly 2-48h
  before competition -- shows its most pronounced neuromuscular-readiness
  ("delayed potentiation") effects at the 6h and 24h marks specifically; one
  comparison protocol reviewed used short cycle-ergometer sprints (6 x 6s),
  though the review's own population is speed/power (mostly team-sport)
  athletes, not endurance cyclists.
  `[ADAPTED: general-endurance/multi-sport]` grounds `plan.py`'s standalone
  day-before-race bike primer (`_bike_prerace_primer_session`,
  `16-race-week.md`) landing at the ~24h mark specifically, not merely
  "sometime in taper week."
- **✓ Rønnestad B.R. & Mujika I. (2014)** — "Optimizing strength training for
  running and cycling endurance performance: A review" — *Scandinavian
  Journal of Medicine & Science in Sports*. Heavy/explosive strength improves
  endurance economy. `[ADAPTED: cycling/running]` rationale for concurrent
  strength work.
- **✓ Sex differences in marathon pacing** — analysis of ~873,000 Berlin
  Marathon finishers — *Scientific Reports* (2026). Men ~2× as likely to "hit
  the wall"; negative or flat pacing is optimal. (Previously mislabeled as
  "The Running Week Research Archive" — that label was fabricated; the study
  itself is real.) `[ADAPTED: running]` supports conservative early pacing for
  ultra swims.
- **~ Walsh J.A. et al.** — prolonged cycling reduces subsequent running
  economy (bike-to-run transition). Not individually verified.
- **~ Millet G.P. & Vleck V.E.** — physiological / metabolic demands of
  running vs cycling in triathletes. Real authors; the attached PubMed ID was
  fabricated. Not individually verified.
- **~ Chapman A.R. et al.** — biomechanics of running after cycling. Not
  individually verified.
- **✓ Hreljac A. (1995)** — "Determinants of the gait transition speed
  during human locomotion: kinematic factors" — *Journal of Biomechanics*,
  28(6):669-677. Identifies peak ankle (dorsiflexor) angular velocity as the
  kinematic determinant of the human walk-to-run preferred transition speed
  (PTS). Verified by title/author/journal search. The broader gait-biomechanics
  literature this paper sits within (Froude-number treatments of gait
  transition, e.g. Alexander's dimensionless-speed framework applied to
  walk/run) converges on a PTS at Froude number ≈ 0.5, which for typical
  adult leg lengths works out to roughly 2.0-2.2 m/s -- individual PTS varies
  with leg length, fitness, terrain, and grade, so this is a well-supported
  *range* with a commonly-cited center, not a single universal cutoff.
  `[ADAPTED: general-endurance]` supports `parse_files._sport_detail`'s
  walk/run FIT-label sanity check (a device "running" activity profile at a
  speed clearly below gait-transition pace is very likely a walk that was
  recorded under the wrong Garmin activity profile).

### Skate-ski cross-training for a cyclist (grounds `43-skate-ski-cross-training.md`)

- **✓ Spiering B.A., Mujika I., Sharp M.A., Foulis S.A. (2021)** — "Maintaining Physical Performance: The Minimal Dose of Exercise Needed to Preserve Endurance and Strength Over Time" — *J Strength Cond Res*, 35(5):1449-1458. Grounds `43-skate-ski-cross-training.md`, `35`.
- **✓ Foster C., Hector L.L., Welsh R., Schrager M., Green M.A., Snyder A.C. (1995)** — "Effects of Specific Versus Cross-Training on Running Performance" — *Eur J Appl Physiol*, 70(4):367-372. Grounds `43-skate-ski-cross-training.md`.
- **✓ Millet G.P., Vleck V.E., Bentley D.J. (2009)** — "Physiological Differences Between Cycling and Running: Lessons from Triathletes" — *Sports Medicine*, 39(3):179-206. Grounds `43-skate-ski-cross-training.md`.
- **✓ Mujika I., Padilla S. (2000)** — "Detraining: Loss of Training-Induced Physiological and Performance Adaptations" (Parts I and II) — *Sports Medicine*, 30(2):79-87 and 30(3):145-154. Grounds `43-skate-ski-cross-training.md` (full entry above).
- **✓ Mujika I. (2010)** — "Intense Training: The Key to Optimal Performance Before and During the Taper" — *Scand J Med Sci Sports*, 20(S2):24-31. Grounds `43-skate-ski-cross-training.md`.
- **✓ Impellizzeri F., Marcora S., Rampinini E., Mognoni P., Sassi A. (2005)** — "Correlations Between Physiological Variables and Performance in High Level Cross Country Off Road Cyclists" — *Br J Sports Med*, 39(10):747-751. Grounds `43-skate-ski-cross-training.md`.
- **✓ Rundell K.W. (1995)** — "Treadmill Roller Ski Test Predicts Biathlon Roller Ski Race Results of Elite U.S. Biathlon Women" — *Med Sci Sports Exerc*, 27(12):1677-1685 (volume 27 is 1995; one catalog record says 1996). Grounds `43-skate-ski-cross-training.md`.
- **✓ Holmberg H.-C., Calbet J.A.L., van Hall G., Saltin B., Jensen-Urstad M. (2002)** — "Peak Oxygen Uptake in Upper Body, Leg and Whole-Body Exercise in Elite Cross-Country Skiers" — *J Physiol*, 539:58P-59P (conference abstract). Grounds `43-skate-ski-cross-training.md`.
- **~ Marterer N. et al. (2023)** — "Effects of Upper Body Exercise Training on Aerobic Fitness and Performance in Healthy People: A Systematic Review" — *Biology (MDPI)*, 12(3):355; author list not fully confirmed. Grounds `43-skate-ski-cross-training.md`.
- **~ Millet G.P. et al. (1998)** — "Cycle Rate Variations in Roller Ski Skating: Effects on Oxygen Uptake and Poling Forces" — *Int J Sports Med*, 19(8):521-525; full author list not captured. Grounds `43-skate-ski-cross-training.md`.
- **~ Seiler K.S., Kjerland G.Ø. (2006)** — "Quantifying Training Intensity Distribution in Elite Endurance Athletes: Is There Evidence for 'Optimal' Distribution?" — *Scand J Med Sci Sports*, 16:49-56; abstract only. Grounds `43-skate-ski-cross-training.md`.
- **✓ Sandbakk Ø., Hegge A.M., Losnegard T., Skattebo Ø., Tønnessen E., Holmberg H.-C. (2016)** — "The Physiological Capacity of the World's Highest Ranked Female Cross-Country Skiers" — *Med Sci Sports Exerc*, 48:1091-1100. Grounds `43-skate-ski-cross-training.md`.
- **✓ Sylta Ø., Tønnessen E., Seiler S. (2014)** — "From Heart-Rate Data to Training Quantification: A Comparison of 3 Methods of Training-Intensity Analysis" — *Int J Sports Physiol Perform*, 9(1):100-107. Grounds `43-skate-ski-cross-training.md`.
- **✓ Foster C. et al. (2001)** — "A New Approach to Monitoring Exercise Training" — *J Strength Cond Res*, 15(1):109-115 (full entry above). Grounds `43-skate-ski-cross-training.md`.
- **✓ Wilson J.M. et al. (2012)** — "Concurrent Training: A Meta-Analysis Examining Interference of Aerobic and Resistance Exercises" — *J Strength Cond Res*, 26(8):2293-2307. Grounds `43-skate-ski-cross-training.md`.
- **✓ Rønnestad B.R., Mujika I. (2014)** — "Optimizing Strength Training for Running and Cycling Endurance Performance: A Review" — *Scand J Med Sci Sports*, 24(4):603-612 (full entry above). Grounds `43-skate-ski-cross-training.md`.
- **✓ Kelsall H.L., Finch C.F. (1996)** — "A Review of Injury Countermeasures and Their Effectiveness for Cross-Country Skiing" — Monash University Accident Research Centre report (non-peer-reviewed). Grounds `43-skate-ski-cross-training.md`.

## Cycling training (native)

Curated for `23-cycling-training.md` (2026-09-07 pass;
`library/research-dossiers/2026-09-07-cycling-training.md` is the raw
research input, not itself citable). Distinct from "Cross-discipline
endurance" above: those entries are cycling/running/tri evidence *adapted
into* the swim engine; these are cycling-native sources for a cycling
athlete's own plan (`engine/cycling-coach` branch, IDEA 008 use case 5).
Per `23-cycling-training.md`'s own header note, these are mechanically
tagged ADAPTED (cycling) only because `00-conventions.md`'s EVIDENCE tag
scheme has no cycling-native value yet — not because they are genuinely
cross-discipline adaptations.

- **✓ Allen H., Coggan A. (2010)** — *Training and Racing with a Power
  Meter* (2nd ed.) — VeloPress. **✓ Allen H., Coggan A., McGregor S.
  (2019)** — *Training and Racing with a Power Meter* (3rd ed.) — VeloPress,
  ISBN 9781937715939. The originating practitioner text for the Coggan
  7-zone %FTP power-training-zone model (Z1 Active Recovery <55%, Z2
  Endurance 56-75%, Z3 Tempo 76-90%, Z4 Lactate Threshold 91-105%, Z5
  VO2max 106-120%, Z6 Anaerobic Capacity 121-150%, Z7 Neuromuscular Power
  >150%) and Normalized Power / Intensity Factor / Training Stress Score
  (`TSS = duration_hours * IF^2 * 100`, `IF = NP/FTP`, NP itself a 30-second
  rolling average raised to the 4th power, averaged, then 4th-rooted).
  Existence/authors/publisher/editions confirmed via publisher and
  bookseller listings; the zone table and TSS/NP formulas independently
  corroborated by multiple convergent secondary practitioner sources
  (TrainingPeaks, TrainerRoad) this session, not a direct primary-text
  read. Same evidentiary tier as `engine/swim_coach/load.py`'s existing
  citation of this book for `SWIM_TSS_INTENSITY_EXPONENT`.
- **✓ Banister E.W., Calvert T.W., Savage M.V., Bach T. (1975)** — "A
  Systems Model of Training for Athletic Performance" — *Australian
  Journal of Sports Medicine*, 7:57-61. The impulse-response ("Banister
  model")/TRIMP origin behind `CTL_TIME_CONSTANT_DAYS`/
  `ATL_TIME_CONSTANT_DAYS`'s underlying math. **Page-range citation debt:**
  independent secondary indexes disagree on pages (57-61 vs. 170-176 in a
  second listing); title/authors/journal/year are consistent. `[ADAPTED:
  general-endurance]` — the general systems-model origin, not cycling- or
  swim-specific by itself.
- **✓ Clarke D.C., Skiba P.F. (2013)** — "Rationale and resources for
  teaching the mathematical modeling of athletic training and performance"
  — *Advances in Physiology Education*, 37:134-152. Reviews the critical-
  power and Banister impulse-response models together; documents Skiba's
  own TSS-family extension into cycling (BikeScore) among other sports.
  `[ADAPTED: cycling]`, Confidence: high — direct engagement with the
  cycling-native metric family.
- **✓ Monod H., Scherrer J. (1965)** — "The Work Capacity of a Synergic
  Muscular Group" — *Ergonomics*, 8(3):329-338 (title/authors/journal/
  volume/pages confirmed by web search this session). The originating
  critical-power (CP) paper: a linear work-vs-time-to-exhaustion
  relationship, generalizing to the modern hyperbolic power-duration
  curve (CP the asymptote, W′ the curvature constant) fit from an
  athlete's own maximal efforts at several different durations, typically
  performed on separate days. `[ADAPTED: general-endurance]`, Confidence:
  high — foundational, near-universally cited origin of the CP construct.
  See `29-ftp-threshold-change-modeling.md`.
- **✓ Poole D.C., Burnley M., Vanhatalo A., Rossiter H.B., Jones A.M.
  (2016)** — "Critical Power: An Important Fatigue Threshold in Exercise
  Physiology" — *Medicine & Science in Sports & Exercise*, 48(11):
  2320-2334 (confirmed by direct fetch this session). Foundational modern
  review: CP is argued to be a genuine physiological boundary, not merely
  a practical proxy — below CP, muscle metabolite concentrations (PCr,
  Pi, pH) and VO2 reach steady state; above CP they progress continuously
  to exhaustion. Explicitly endorses multi-trial estimation: CP/W′ are
  derived from several constant-power efforts to exhaustion at different
  durations, "typically performed on different days," not from one test.
  `[ADAPTED: general-endurance]`, Confidence: high — a leading, heavily-
  cited review in the field, not cycling- or swim-specific by itself.
- **✓ Triska C., Karsten B., Heidegger B., et al. (2017)** — "Reliability
  of the parameters of the power-duration relationship using maximal
  effort time-trials under laboratory conditions" — *PLOS ONE*,
  12(12):e0189776 (confirmed by direct fetch this session). 10 well-
  trained male triathletes, three lab sessions (one familiarization + two
  test sessions, ≥72h apart), each session three fixed-duration
  (12/7/3-min) maximal time-trial efforts feeding the CP/W′ fit.
  **Test-retest reliability, Test I vs. Test II: CP ICC=0.94, CV=2.6%**
  (Familiarization vs. Test I: ICC=0.86, CV=4.1% — the familiarization
  effect itself is real and sizeable). Mean bias between repeat CP
  readings −2W, 95% limits of agreement ±21W. W′ reliability markedly
  worse (Test II CV=8.2%; Familiarization vs. Test I CV=25.3%) — the
  curvature parameter is a noisier read than CP itself. `[ADAPTED:
  general-endurance]` (triathletes tested on a cycle ergometer),
  Confidence: high — the concrete quantitative anchor `29-ftp-threshold-
  change-modeling.md` uses for "how much of a swing in a threshold-power
  reading is plausibly real vs. measurement noise" (roughly 2.6-4.1% CV
  even under controlled lab conditions with genuinely maximal, purpose-
  built test efforts — a looser bound than an athlete's own uncontrolled
  real training sessions should be expected to beat).
- **✓ Karsten B., Petrigna L., Klose A., et al. (2021)** — "Relationship
  Between the Critical Power Test and a 20-min Functional Threshold Power
  Test in Cycling" — *Frontiers in Physiology*, 11:613151 (confirmed by
  direct fetch this session). CP (mean 256W) and FTP-from-single-20min-
  test (mean 249W, FTP = 95% of 20-min average power) correlate strongly
  (r=0.969) but are **not interchangeable** — wide limits of agreement
  (−19 to +33W), >90% probability of a meaningfully different (>1%
  smallest-worthwhile-change) reading between the two methods for a given
  individual. `[ADAPTED: cycling]`, Confidence: high — direct cycling
  population. Grounds why a single-test/single-number threshold estimate
  (whether a 20-min field test or a vendor's `app_estimate`) is a
  narrower, less robust construct than a power-duration curve built from
  multiple real efforts.
- **✓ Barsumyan A., Shyla R., Saukkonen A., Soost C., Graw J.A., Burchard
  R. (2025)** — "Quantifying training response in cycling based on
  cardiovascular drift using machine learning" — *Frontiers in Artificial
  Intelligence*, 8:1623384 (confirmed by direct fetch this session). 20
  male cyclists, monthly standardized submaximal sessions (75% FTP, 60
  min) over 5 months, 80 paired month-to-month comparisons. Athletes whose
  cardiovascular drift/aerobic decoupling *improved* between consecutive
  monthly tests were classified "responders" by ML models reaching
  0.87-0.93 cross-validation accuracy; authors conclude decoupling trend
  across sessions is "a reliable indicator of response to training
  stimulus." `[ADAPTED: cycling]`, Confidence: medium — a real, recent,
  purpose-built study directly on the cross-session-trend question, but
  small (n=20, all male), single-intensity protocol, and the authors
  themselves call for larger-cohort replication. The best evidence found
  this session that a decoupling/EF TREND across multiple comparable real
  sessions (not one ride's own first-half/second-half split) is genuine
  fitness signal.
- **✓ Vermeire K., Ghijs M., Bourgois J., Boone J. (2022)** — "The
  Fitness-Fatigue Model: What's in the Numbers?" — *International Journal
  of Sports Physiology and Performance*, 17(5):810-813. Commentary urging
  caution interpreting fitness-fatigue-model parameters (incl. time
  constants) as fixed physiological truths rather than technique/data-
  sensitive fitted values. `[ADAPTED: general-endurance]`, Confidence:
  medium — model-class critique, not cycling-specific data.
- **✓ Marchal A., Benazieb O., Weldegebriel Y., et al. (2025)** —
  "Statistical flaws of the fitness-fatigue sports performance prediction
  model" — *Scientific Reports*, 15:3706. Elite short-track speed skaters
  (NOT cyclists); found the model ill-conditioned (fitness/fatigue time
  constants not simultaneously identifiable from typical training data)
  and prone to overfitting (fatigue term improves training-set fit but not
  cross-validated prediction). Does not address TrainingPeaks/Coggan's
  specific 42/7-day parameters directly. `[ADAPTED: general-endurance]`,
  Confidence: low-medium for relevance to cycling specifically — genuine
  statistical caution about the model class, wrong sport for direct
  transfer. **Net honest conclusion on 42/7:** a well-established
  practitioner convention, not independently validated by outcome data for
  cycling in anything found this session — keep `load.py`'s existing
  "PROVISIONAL" framing.
- **✓ Kontro H., Mastracci A., Cheung S.S., MacInnis M.J. (2026)** — "The
  three-dimensional impulse-response model: Modeling the training process
  in accordance with energy system-specific adaptation" — *PLOS ONE*,
  21(2):e0341721 (title/authors/journal/volume confirmed by direct fetch
  this session, both the PLOS ONE page and its independently-mirrored PMC
  copy). The most direct attempt found this session at extending a
  Banister-style impulse-response model to track **critical power (CP)
  change itself** (alongside W′ and Pmax) rather than only a generic
  "performance"/"form" output — genuinely on-topic for whether training
  load predicts *threshold* change specifically, not just readiness. Cites
  Vermeire et al. (2022) directly for the same one-dimensional-load
  critique above ("since the training adaptations performing such
  different training sessions with a similar [training load] are totally
  different, the relationship with performance improvement will always be
  distorted"). **Explicitly NOT outcome-validated: the authors' own words
  are "the presented model has not been under strict scientific scrutiny"
  and "no published data exist to support the energy-system specific model
  parameters."** No dataset with real outcome data is reported — one
  illustrative case-study figure (a single category-3 female cyclist over
  ~2.5 years) is a worked example, not a validation cohort (n not
  reported). `[ADAPTED: general-endurance]`, Confidence: low — a real,
  current, peer-reviewed proposal that CP-specific impulse-response
  modeling is where this research direction is heading, but a theoretical
  framework awaiting its own validation, not evidence that such modeling
  already works. See `29-ftp-threshold-change-modeling.md`.
- **✓ Galán-Rioja M.Á., González-Ravé J.M., González-Mohíno F., Seiler S.
  (2023)** — "Training Periodization, Intensity Distribution, and Volume
  in Trained Cyclists: A Systematic Review" — *International Journal of
  Sports Physiology and Performance*, 18(2):112-122. 7 studies, PRISMA
  methodology. Traditional periodization: 7.5-10.76 h/week, pyramidal TID.
  Block periodization: 1-8-week blocks, 8.75-11.68 h/week, pyramidal or
  polarized TID. **"No evidence is currently available favoring a specific
  periodization model"** in trained road cyclists over 8-12-week windows.
  Does **not** contain a week-to-week volume-progression-*rate* number
  (checked specifically) — see `23-cycling-training.md`'s honest-gap note.
  `[ADAPTED: cycling]`, Confidence: high — direct cycling population,
  systematic review.
- **✓ Clarsen B., Krosshaug T., Bahr R. (2010)** — "Overuse Injuries in
  Professional Road Cyclists" — *American Journal of Sports Medicine*,
  38(12):2494-2501. 109 of 116 riders, 7 professional teams; 94 overuse
  injuries: lower back 45%, knee 23% (anterior knee pain a study focus).
  The best-grounded single source found for road-cycling overuse/knee-
  injury prevalence — four independent confirmations this session (SAGE,
  PubMed, ResearchGate, Oslo Sports Trauma Research Centre's own hosted
  copy). `[ADAPTED: cycling]`, Confidence: high.
- **✓ Bini R., Priego-Quesada J. (2022)** — "Methods to determine saddle
  height in cycling and implications of changes in saddle height in
  performance and injury risk: A systematic review" — *Journal of Sports
  Sciences*, 40(4):386-400. 41 included studies (screened from 29,398
  identified). Patellofemoral compressive force inversely related to
  saddle height; a 5% saddle-height change altered knee kinematics 35%,
  moments 16%; 25-30 degree knee flexion at bottom-dead-center recommended.
  Review's own text flags the underlying body/bike/training-load-to-knee-
  pain evidence base as still comparatively thin. `[ADAPTED: cycling]`,
  Confidence: medium-high.
- **✓ Protzen G., Inoue A., Buzzachera C., Doma K., Devantier-Thomas B.,
  Herrero-Molleda A., García-López J., Boullosa D. (2026)** — "The
  Physiology of Contemporary Olympic Cross-Country Mountain Biking: A
  Systematic Review" — *Sports Medicine - Open*, 12:16. Direct full-text
  PMC read this session. XCO racing: ~25% of race time above maximal
  aerobic power, 3-10s surges repeated 15-20x/lap; VO2max comparable to or
  exceeding road cyclists; growing anaerobic-capacity contribution as
  courses get more technical; technical terrain imposes real physiological
  stress independent of mechanical power output. A genuinely distinct
  MTB (XCO) physiological-demand profile, not road cycling relabeled.
  `[ADAPTED: cycling]`, Confidence: high.
- **✓ Fallon T., Palmer D., Bigard X., Heron N. (2025)** — "Epidemiology of
  injury and illness across all the competitive cycling disciplines: a
  systematic review and meta-analysis" — *BMJ Open Sport & Exercise
  Medicine*, 11(3):e002364. Direct full-text PMC read this session.
  Injury incidence/365 days: BMX 4.59, road 3.68, para 3.62, MTB 3.61,
  track 3.45. Upper-limb (crash-driven) injuries dominate acute injury
  across disciplines; road-cycling-specific overuse studies show the
  opposite, lower-limb-dominant pattern (cf. Clarsen et al. 2010 above).
  **States explicitly: "cyclocross, gravel cycling, indoor cycling, trials
  and esports have not been represented to date within the research."**
  The strongest direct confirmation that cyclocross-specific
  epidemiology research is a genuine, acknowledged literature gap.
  `[ADAPTED: cycling]`, Confidence: medium-high.
- **✓ Fallon T., Fischer N., Heron N. (2025)** — "Injury epidemiology in
  cyclocross. A preliminary study" — *The Physician and Sportsmedicine*,
  published online 2025-11-13. Prospective observational study, 2025
  British National Cyclocross Championships: 534 riders, 6.7% injury rate,
  predominantly moderate acute injuries — a pattern the authors state
  differs from road/MTB. Self-described "preliminary"; single event, one
  country, not yet independently replicated; same research group as the
  meta-analysis above (Queen's University Belfast / British Cycling
  medical department). The first real cyclocross-specific epidemiology
  study found this session. `[ADAPTED: cycling]`, Confidence: low-medium.
- **⚠ Carmichael R.D., Heikkinen D.J., Mullin E.M., McCall N.R. (2017)** —
  "Physiological response to cyclocross racing" — *Sports and Exercise
  Medicine - Open Journal*, 3(3):74-80. **REJECTED, do not cite:** the
  paper is real (title/authors/journal/volume/pages confirmed via
  ResearchGate and the journal's own citation-export page), but its
  publisher, Openventio Publishers, appears on Beall's List of potentially
  predatory open-access publishers (independently confirmed this session,
  including a third-party "flaky academic journals" review naming this
  exact title). Same category as `reference_list.md`'s already-demoted
  Smith & Thomas/Hilaris entry above. Fallon et al. (2025, both entries
  above) are the legitimate cyclocross-specific sources; this one is
  recorded here only so a future pass doesn't re-discover and re-verify it
  without knowing it was already checked and rejected.

- **✓ Barsumyan A., Soost C., Burchard R. (2025)** — "Enhanced durability
  predicts success in amateur road cycling: evidence of power output
  declines" — *Frontiers in Sports and Active Living*, 7:1530162. Fourteen
  endurance-trained amateur road cyclists (mean age 37.5, VO2max ~52
  ml/kg/min); a fatiguing protocol (70-80% of initial 20-min TT power until
  1,000 kJ of work) followed by 5- and 20-min time trials in fresh vs
  fatigued states. **Successful** cyclists' mean power decline first-to-last
  over the fatigued 20-min effort was ~6.5%, vs ~12.5% for **less
  successful** ones; no group difference on the 5-min effort or in HR
  response. Grounds `interval_analysis.FADE_FLAG_PCT = 10.0` (the
  within-interval power-fade flag) — see `11-workout-analytics.md`'s
  "Deterministic activity-stream interval analyzer" section. Existence /
  authors / journal / year confirmed via PubMed and the publishing journal
  (Frontiers) this session. `[ADAPTED: cycling]`, Confidence: medium — a
  single small trained-amateur road-cycling study measuring a fixed
  fatiguing protocol, not this athlete's population or field intervals.

### Periodization frameworks & interval-design taxonomy (grounds `24-cycling-periodization-intervals.md`)

Added 2026-09-08, continuing the `engine/cycling-coach` branch (PR #167).
Unlike the cycling-native entries just above, these three sources are
genuinely multi-sport syntheses (endurance training theory generally, not
a cyclist-specific trial population) applied to this athlete's cycling
plan — tagged `[ADAPTED: general-endurance]` in `24-cycling-periodization-
intervals.md`, not `[EVIDENCE: cycling]`.

- **✓ Seiler S. (2010)** — "What is Best Practice for Training Intensity
  and Duration Distribution in Endurance Athletes?" — *International
  Journal of Sports Physiology and Performance*, 5(3):276-291. Synthesizes
  training-intensity-distribution data across elite endurance athletes
  (cross-country skiing, rowing, running, cycling) training 10-13x/week:
  a convergent ~80% low-intensity / ~20% high-intensity ("polarized")
  pattern with minimal moderate-intensity ("grey zone") work; notes
  intensification studies on already-trained athletes don't convincingly
  show added high-intensity work improves long-term performance further.
  Confirmed via the publishing journal (Human Kinetics/IJSPP) directly
  plus independent secondary convergence (Semantic Scholar, ResearchGate)
  this session — over 1,100 citations, among the most-cited papers in
  endurance training science. Multi-sport synthesis, not a cyclist-
  specific cohort. `[ADAPTED: general-endurance]`, Confidence: high.
- **✓ Issurin V.B. (2008)** — "Block periodization versus traditional
  training theory: a review" — *The Journal of Sports Medicine and
  Physical Fitness*, 48(1):65-75. Foundational review proposing
  concentrated-mesocycle ("block") periodization — sequential,
  narrow-target training blocks exploiting the residual training effect
  of each, rather than simultaneous development of many fitness qualities
  — as an alternative to traditional multi-target periodization. General
  training-theory review across sports, not cycling-specific. Confirmed
  via PubMed (PMID 18212712) plus independent convergence (ResearchGate,
  Semantic Scholar) this session. `[ADAPTED: general-endurance]`,
  Confidence: medium (theory/review-level, not an empirical cycling
  trial; Galán-Rioja et al. 2023, already above, independently
  corroborates that concentrated block periodization is actually used —
  1-8-week blocks — and effective in trained cyclists specifically).
- **✓ Buchheit M., Laursen P.B. (2013)** — "High-Intensity Interval
  Training, Solutions to the Programming Puzzle: Part I: Cardiopulmonary
  Emphasis" — *Sports Medicine*, 43(5):313-338; and "...Part II:
  Anaerobic Energy, Neuromuscular Load and Practical Applications" —
  *Sports Medicine*, 43(10):927-954. **✓ Laursen P., Buchheit M. (2019)**
  — *Science and Application of High-Intensity Interval Training:
  Solutions to the Programming Puzzle* — Human Kinetics (the book-length
  successor to the two-part review, same author pair). Together the
  originating source for the interval-design taxonomy this project draws
  its cycling interval-session-shape templates from: work-bout duration
  and work:rest ratio (not intensity alone) set the physiological target
  — long steady/near-steady bouts target sustained lactate-threshold-
  adjacent adaptations; short, fixed-ratio "short-short" formats (e.g.
  30s/15s, 40s/20s) exploit VO2-kinetics priming to accumulate high
  time-at-VO2max at lower per-rep neuromuscular cost than long intervals.
  Multi-sport text (endurance and team sports broadly), not cycling-
  specific. Confirmed via the publishing journal (Springer/Sports
  Medicine, two-part review) and publisher (Human Kinetics, book) plus
  independent secondary convergence (Semantic Scholar: Part I >1,000
  citations) this session. `[ADAPTED: general-endurance]`, Confidence:
  high (near-universal adoption as the standard HIIT-programming
  reference across endurance sports, though not cycling-specific trial
  data).

### Multi-race-season periodization (grounds `31-multi-race-season-periodization.md`)

Curated for the multi-race-season-macro build (`engine/multi-race-season-
macro` branch, 2026-09-14): a season with several goal races rather than
one, and how much a "peak" can repeat between them.

- **✓ Bompa T.O. (1999)** — *Periodization: Theory and Methodology of
  Training*, 4th edition — Human Kinetics. Real, well-known foundational
  periodization textbook (the same "godfather of periodization" author
  already invoked by name in general strength/conditioning literature).
  Its mono-/bi-/tri-cyclical annual-plan model states that when an athlete
  has 3-5 major competitions scheduled within one year, a double or
  triple/multiple periodization structure — several distinct
  preparatory-competitive-transition cycles chained across the season,
  rather than one continuous macrocycle — is the appropriate model; more
  frequent peaking within a year carries more cumulative stress, so
  competitions still need real prioritization even within that chained
  structure. The primary text itself was not directly fetched this session
  (not freely available online); confirmed via a direct-fetched secondary
  source that quotes and cites this specific title/author/edition/year
  directly — see "Maryland USA Powerlifting — periodization blog" in
  "Practical / non-journal resources" below for that verification page.
  `[ADAPTED: general-endurance]`, Confidence: medium (a textbook/theory
  framework, not an empirical trial — same footing this project already
  gives Issurin 2008 above, and the same "confirmed via a secondary source
  quoting the primary text" caveat this project already applies to Ric
  Stern's ramp-test figure, though that case had no primary text at all
  rather than an unreachable one).
- **✓ Neary P.J., Bhambhani Y., McKenzie D.C. (2003)** — "Effects of
  Different Stepwise Reduction Taper Protocols on Cycling Performance" —
  *Canadian Journal of Applied Physiology*, 28(4):576-587. Verified via
  the publisher (NRC Research Press) plus independent secondary
  convergence. A 7-day, 50%-volume-cut taper (intensity held) produced a
  significant 5.4% improvement in a simulated 20km time trial.
  `[EVIDENCE: cycling]`, Confidence: medium — grounds `engine/swim_coach/
  plan_check.py`'s short-event taper constants.
- **✓ Houmard J.A. (1991)** — "Impact of Reduced Training on Performance
  in Endurance Athletes" — *Sports Medicine*, 12(6):380-393. Verified via
  Springer + PubMed. Review: performance maintained or improved with
  60-90% volume cuts over 6-21 days, provided training frequency drops no
  more than ~20%. `[EVIDENCE: cycling]`, Confidence: medium-high —
  peer-reviewed backstop for this file's B-race mini-taper constant.
- **✓ Rønnestad B.R., Hansen E.A., Raastad T. (2010)** — "In-season
  strength maintenance training increases well-trained cyclists'
  performance" — *European Journal of Applied Physiology*, 110(6):
  1269-1282. Verified via Springer + PubMed. 1x/week strength maintenance
  through 13 weeks of competition season preserved prep-period strength/
  thigh-CSA gains with no negative effect on VO2max or cycling economy.
  `[EVIDENCE: cycling]`, Confidence: high.

### Altitude & environmental power adjustment (grounds `30-altitude-power-adjustment.md`)

Curated for the elevation-aware-compliance build (`engine/elevation-aware-
compliance` branch, 2026-09-13). Distinct from the periodization/interval
sources above: these ground the altitude-VO2max/power-decrement question
specifically — two general-endurance sources plus one cycling-native race
dataset, all directly web-verified this session (title/authors/journal/
year/key figures fetched from the primary or PubMed-indexed source, not
recalled from memory).

- **✓ Garvican-Lewis L.A., Clark B., Martin D.T., Schumacher Y.O.,
  McDonald W., Stephens B., et al. (2015)** — "Impact of Altitude on Power
  Output during Cycling Stage Racing" — *PLoS ONE*, 10(12):e0143028. Real
  elite road cyclists' own power-meter data (a 7-day near-sea-level race
  simulation in Australia, n=12; a 14-day international stage race at
  moderate-high altitude in China, n=14; plus a lab power-profile arm,
  n=12) — not a simulated-altitude estimate. Against a ~600m baseline:
  mean power not significantly different below 2000m absolute; maximal
  mean power for 240s/600s efforts already 4.1%/7.8% lower at 1000-2000m;
  mean power ~12.3-12.4% lower above 2000m. Authors' own summary: "a
  decline in MMP for 240 and 600 s of ~6% per 1000 m above sea-level."
  `[EVIDENCE: cycling]`, Confidence: high for population/modality match
  (elite professionals, real races) — grounds `interval_analysis.
  ALTITUDE_POWER_DECREMENT_PCT_PER_1000M`. Full-text figures confirmed via
  direct fetch of the PMC-hosted version this session.
- **✓ Fulco C.S., Rock P.B., Cymerman A. (1998)** — "Maximal and
  submaximal exercise performance at altitude" — *Aviation, Space, and
  Environmental Medicine*, 69(8):793-801. Citation verified via PubMed
  (PMID 9715971). Cross-sport review: VO2max reduced in smaller increments
  from ~580m, then ~1%/100m above 1500m (~10%/1000m); submaximal
  performance decrements can appear as low as ~700m for 20+-minute events.
  `[ADAPTED: general-endurance]`, Confidence: medium — foundational,
  widely-cited review-level synthesis, not cycling-specific data. **Test:**
  prefer this athlete's own logged elevated-ride data over this figure once
  enough accumulates.
- **✓ Wehrlin J.P., Hallén J. (2006)** — "Linear decrease in VO2max and
  performance with increasing altitude in endurance athletes" — *European
  Journal of Applied Physiology*, 96(4):404-412. Eight elite
  endurance-trained runners, hypobaric chamber, simulated altitudes
  300-2800m: VO2max declined linearly ~6.3%/1000m (range 4.6-7.5%) with no
  clear low-altitude floor in this small elite sample — a more aggressive,
  threshold-free version of the effect than Fulco (1998) or Garvican-Lewis
  (2015) found. `[ADAPTED: running]`, Confidence: medium — small n (8),
  running not cycling, simulated not real. Included as the honest
  disagreeing data point, not adopted as the engine's rate. **Test:** same
  as Fulco (1998) above.
- **✓ Javaloyes A., Sánchez-Jiménez J.L., Peña-González I.,
  Moya-Ramón M., Mateo-March M. (2025)** — "The Role of Cadence and Torque
  in Fatigue-Related Power Output Decline in Cycling's Grand Monuments" —
  *Sports (Basel)*, 13(11):406. 64 professional male cyclists' real
  race-file power/cadence/torque data across the five cycling Monuments
  (2021-2023), fresh vs. fatigued (post 30-60 kJ/kg accumulated work).
  Top-5 finishers hold power/torque more durably than 6th-30th-ranked
  riders as fatigue accumulates; cadence/torque strategy shifts with
  fatigue. Studies whole-race durability, NOT an isolated climbing-vs-flat
  power comparison, and proposes no numeric correction factor — checked
  specifically for a distinct, quantifiable "sustained-climbing power
  penalty" separate from ordinary fatigue; none exists here or in any other
  source found this session. `[EVIDENCE: cycling]`, Confidence: medium.
  Cited to document a negative result honestly (no correction was built
  from it), not to ground a built feature — see `29-altitude-power-
  adjustment.md`'s "Question 1" section.

### Cycling start analysis (grounds `39-cycling-start-analysis.md`)

All located and read (abstract minimum) 2026-10; no DOIs kept (see header). `[ADAPTED: cycling]` unless noted; no peer-reviewed power-file CX start study exists.

- **✓ Kordi M., van Rijswijk I. (2024)** — "Performance analysis and mechanical determinants of the opening lap of the team sprint in elite-level track cycling" — *European Journal of Sport Science, 24(9):1240-1246*. Supports: lead-leg peak torque and peak power predict 15/65/125 m; first 15 m matters most.
- **✓ Janssen I., Cornelissen J. (2017)** — "Pedal forces during the BMX and track sprint cycling start" — *ISBS Proceedings Archive, 35(1):793-796 (proceedings)*. Supports: higher effective force gives a faster first stroke; lead leg beats trail leg.
- **✓ Padulo J., Ardigò L., Milić M., Powell D. (2016)** — "Electromyographic analysis of riding posture during the bicycling start moment" — *Motriz, 22(4):237-242*. Supports: standing start about 10% faster over the first 5 m.
- **✓ Daneshfar A., Petersen C., Gahreman D., Knechtle B. (2020)** — "Power analysis of field-based bicycle motor cross (BMX)" — *Open Access Journal of Sports Medicine, 11:113-121*. Supports: 14 sub-elite BMX, SRM 1 Hz, peak 1288.7 W at 2.34 s.
- **✓ Rylands L.P., Roberts S.J., Hurst H.T. (2017)** — "Effect of gear ratio on peak power and time to peak power in BMX cyclists" — *European Journal of Sport Science, 17(2):127-131*. Supports: bigger gear gave higher peak power, time to peak unchanged.
- **✓ Rylands L., Roberts S.J., Hurst H., Bentley I. (2016)** — "Effect of cadence selection on peak power and time of power production in elite BMX riders: a laboratory based study" — *Journal of Sports Sciences, 35:1372-1376*. Supports: fastest time to peak 2.5 s at 120 rpm, 3.0-3.5 s elsewhere.
- **✓ Rylands L.P., Roberts S.J., Hurst H.T. (2015)** — "Variability in laboratory vs. field testing of peak power, torque, and time of peak power production among elite bicycle motocross cyclists" — *Journal of Strength and Conditioning Research, 29(9):2635-2640*. Supports: field peak power about 34% above lab, shorter time to peak.
- **✓ Rylands L., Roberts S.J. (2014)** — "Relationship between starting and finishing position in World Cup BMX racing" — *International Journal of Performance Analysis in Sport, 14(1):14-23*. Supports: position at the second gate predicts finish (tau 0.57-0.58).
- **✓ Dorel S., Hautier C.A., Rambaud O., Rouffet D., Van Praagh E., Lacour J.-R., Bourdin M. (2005)** — "Torque and power-velocity relationships in cycling: relevance to track sprint performance in world-class cyclists" — *International Journal of Sports Medicine, 26(9):739-746*. Supports: Pmax 1600 W at optimal cadence 129.8 rpm.
- **✓ Gardner A.S., Martin J.C., Martin D.T., Barras M., Jenkins D.G. (2007)** — "Maximal torque- and power-pedaling rate relationships for elite sprint cyclists in laboratory and field tests" — *European Journal of Applied Physiology, 101(3):287-292*. Supports: lab and field Pmax and optimal cadence (128-129 rpm) agree.
- **✓ Wackwitz T.A., Minahan C.L., King T., Du Plessis C., Andrews M.H., Bellinger P.M. (2020)** — "Quantification of maximal power output in well-trained cyclists" — *Journal of Sports Sciences, 39(1):84-90*. Supports: trained cyclists Pmax about 1311-1320 W at 116-118 rpm.
- **✓ Wackwitz T., Minahan C., Menaspà P., Crampton M., Bellinger P. (2023)** — "The influence of cadence on fatigue during maximal sprint cycling in world-class and elite sprint cyclists" — *Journal of Sports Sciences, 41(24):2229-2235*. Supports: about 15-17 W lost per stroke; bigger gear, fewer strokes, less decrement. Volume/pages/DOI as printed by the record page, unverified.
- **✓ Tomas A., Ross E.Z., Martin J.C. (2010)** — "Fatigue during maximal sprint cycling: unique role of cumulative contraction cycles" — *Medicine & Science in Sports & Exercise, 42(7):1364-1369*. Supports: power falls by a similar increment per revolution; 30-s decline 52-59%.
- **✓ Driss T., Vandewalle H. (2013)** — "The measurement of maximal (anaerobic) power output on a cycle ergometer: a critical review" — *BioMed Research International*. Supports: fatigue index the least reliable Wingate index. Volume unverified.
- **✓ Coleman D.A., Wiles J.D., Nunn M., Smith M.F. (2005)** — "Reliability of sprint test indices in well-trained cyclists" — *International Journal of Sports Medicine, 26(5):383-387*. Supports: CV 4.5% peak, 2.4% mean, 17.2% fatigue index.
- **✓ Mendez-Villanueva A., Bishop D., Hamer P. (2007)** — "Reproducibility of a 6-s maximal cycling sprint test" — *Journal of Science and Medicine in Sport, 10(5):323-326*. Supports: trial 1 4.9% lower; CV 1.8-2.8%.
- **✓ Passfield L., Doust J.H. (1999)** — "Effect of endurance exercise on 30 s Wingate sprint in cyclists" — *Journal of Physiology congress abstract*. Supports: fatigue index 55 +/- 14% in trained cyclists; weak (abstract only).
- **✓ Glaister M., Stone M.H., Stewart A.M., Hughes M., Moir G.L. (2005)** — "The influence of recovery duration on multiple sprint cycling performance" — *Journal of Strength and Conditioning Research, 19(4):831-837*. Supports: 30 s vs 10 s recovery: about 4% peak, 26% mean power.
- **✓ Dale J., Muniz D., Cimadoro G., Glaister M. (2022)** — "The short-term recovery of sprint cycling performance" — *Journal of Science and Cycling*. Supports: recovery tau about 131 s, incomplete two-phase recovery; strength-trained men, not cyclists.
- **✓ Girard O., Mendez-Villanueva A., Bishop D. (2011)** — "Repeated-sprint ability - part I: factors contributing to fatigue" — *Sports Medicine, 41(8):673-694*. Supports: fatigue is falling peak power/work across reps; muscular and neural causes.
- **✓ Brisswalter J., Wu S.S.X., Sultana F., Bernard T., Abbiss C.R. (2014)** — "Age difference in efficiency of locomotion and maximal power output in well-trained triathletes" — *European Journal of Applied Physiology, 114(12):2579-2586*. Supports: sprint power -36% from age 20-29 to over 70.
- **✓ Iglesias-Pino J., Herrero-Molleda A., Saavedra-García M.Á., García-López J. (2023)** — "Concurrent validity and reliability of two portable powermeters (Power2Max vs. PowerTap) to measure different types of efforts in cycling" — *Sensors, 23(18):7745*. Supports: agreement questionable above 500 W; poor sprint cadence reliability.
- **✓ Hays A., Devys S., Bertin D., Marquet L., Brisswalter J. (2018)** — "Understanding the physiological requirements of the mountain bike cross-country Olympic race format" — *Frontiers in Physiology, 9:1062*. Supports: lap 1 spends 32.8% above maximal aerobic power vs 24.0% by lap 3.
- **✓ Næss S., Sollie O., Gløersen Ø.N., Losnegard T. (2021)** — "Exercise intensity and pacing pattern during a cross-country Olympic mountain bike race" — *Frontiers in Physiology, 12:702415*. Supports: W' per bout 0.113 in the start lap to 0.045 in the last.
- **✓ Granier C., Abbiss C.R., Aubry A., Vauchez Y., Dorel S., Hausswirth C., Le Meur Y. (2018)** — "Power output and pacing during international cross-country mountain bike cycling" — *International Journal of Sports Physiology and Performance, 13(9):1243-1249*. Supports: fast start then even pacing.
- **✓ Macdermid P.W., Morton R.H. (2012)** — "A longitudinal analysis of start position and the outcome of World Cup cross-country mountain bike racing" — *Journal of Sports Sciences, 30(2):175-182*. Supports: finish position depends strongly on start position.
- Wolfe K. (2014) TrainingPeaks blog "Power Analysis of a Cyclocross Race" (one CX start, 1100 W peak / 743 W 15-s mean; n=1 anecdote); Matheny F., RoadBikeRider "Improving bicycling sprinting form" and Liv Cycling "How to sprint" (ease pedal pressure while shifting). Practical resources, not EVIDENCE/ADAPTED.

- **Companion sources for `40-cycling-start-technique-and-drills.md`** (all located and read, abstract minimum; no DOIs kept):
- **✓ Padulo J., Laffaye G., Bertucci W., Chaouachi A., Viggiano D. (2014)** — "Optimisation of starting conditions in track cycling" — *Sport Sciences for Health*. Supports: standing +10% over 5 m; crank angle 71 deg beats 47 deg. Volume and pages unverified.
- **✓ Kristoffersen M., Sandbakk Ø., Rønnestad B.R., Gundersen H. (2019)** — "Comparison of short-sprint and heavy strength training on cycling performance" — *Frontiers in Physiology, 10:1132*. Supports: 3x4 standstill sprints of 4-8 s, 2x/week for 6 weeks: 6-s sprint +4.7% vs heavy strength.
- **✓ Barranco-Gil D., Hernández-Belmonte A., Rodríguez-Rielves V., et al. (2025)** — "Off- and on-bike resistance training in cyclists: a randomized controlled trial" — *Medicine & Science in Sports & Exercise, 57(2):296-304*. Supports: squats and on-bike low-cadence work gave similar Wingate gains (+4.1%, +4.3%).
- **✓ Stone M.H., Sands W.A., Carlock J., et al. (2004)** — "The importance of isometric maximum strength and peak rate-of-force development in sprint cycling" — *Journal of Strength and Conditioning Research, 18(4):878-884*. Supports: isometric max strength correlates with standing-start sprint times (n=50).
- **✓ Gross M., Gross T. (2019)** — "Relationship between cyclic and non-cyclic force-velocity characteristics in BMX cyclists" — *Sports, 7(11):232*. Supports: 12 elite BMX: squat-jump force vs start torque r=0.77; high-velocity qualities did not transfer.
- **✓ Bertucci W.M., Hourde C. (2011)** — "Laboratory testing and field performance in BMX riders" — *Journal of Sports Science and Medicine, 10:417-419*. Supports: lab tests explained 41-66% of 5-75 m time, nothing of the first 5.2 m.
- **✓ Merkes P.F.J., Menaspà P., Abbiss C.R. (2020)** — "Power output, cadence, and torque are similar between the forward standing and traditional sprint cycling positions" — *Scandinavian Journal of Medicine & Science in Sports*. Supports: similar power in both standing positions. Title as paraphrased by the record, unverified.
- **✓ Connolly S., Peeling P., Binnie M.J., et al. (2023)** — "Assessing the rate of torque development in sprint cycling: a methodological study" — *European Journal of Sport Science, 23(6):964-974*. Supports: rate of torque development most reliable over downstrokes 2-3 of a 5-s or longer sprint.
- **✓ Grigg J. (2019)** — "A biomechanical analysis of the BMX SX gate start" — *doctoral thesis, Bond University (weak: thesis, tiny n)*. Supports: back set position faster; reaction training did not transfer to ramp start time.
- Practitioner, not evidence: Overton F. (2022) FasCat "The Perfect Cyclocross Race Start" (clipped foot at 2 o'clock, clip-in reps, gear by surface); Myerson A. (2017) Cycle-Smart "Where it all starts" (gear one cog off the easiest, shift as speed rises).

### Ultra MTB / 6-24 h cycling (grounds `42-ultra-mtb-endurance.md`)

- **✓ Matta G. et al. (2020)** — "Pacing and performance during the World 24-hour Mountain Bike Championships" — *ECSS Congress abstract*. ⚠ Abstract only. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Knechtle B., Bragazzi N.L., Rosemann T., Rüst C.A. (2015)** — "Pacing in a self-paced world record attempt in 24-h road cycling" — *SpringerPlus, 4:650*. ⚠ n=1. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Scholz H. et al. (2021)** — "Changes in sex difference in time-limited ultra-cycling races from 6 hours to 24 hours" — *Medicina, 57(9):923*. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Neumayr G. et al. (2004)** — "Effect of ultramarathon cycling on the heart rate in elite cyclists" — *British Journal of Sports Medicine, 38(1):55-59*. ⚠ n=10. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Martin L. et al. (2012)** — "Even between-lap pacing despite high within-lap variation during mountain biking" — *International Journal of Sports Physiology and Performance, 7(3):261-270*. ⚠ n=6. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Abbiss C.R., Laursen P.B. (2008)** — "Describing and understanding pacing strategies during athletic competition" — *Sports Medicine, 38(3):239-252*. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Abbiss C.R. et al. (2006)** — "Dynamic pacing strategies during the cycle phase of an Ironman triathlon" — *Medicine & Science in Sports & Exercise, 38(4):726-734*. ⚠ n=6. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Deusch H. et al. (2021)** — "Pacing in time-limited ultramarathons from 6 to 24 hours—the aspects of age, sex and performance level" — *Sustainability, 13(5):2705*. ⚠ Running. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Bescós R. et al. (2012)** — "High energy deficit in an ultraendurance athlete in a 24-hour ultracycling race" — *Proceedings (Baylor University Medical Center), 25(2):124-128*. ⚠ n=1. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Chlíbková D. et al. (2014)** — "The prevalence of exercise-associated hyponatremia in 24-hour ultra-mountain bikers, 24-hour ultra-runners and multi-stage ultra-mountain bikers in the Czech Republic" — *Journal of the International Society of Sports Nutrition, 11:3*. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Lahart I.M. et al. (2013)** — "Challenges in maintaining emotion regulation in a sleep and energy deprived state induced by the 4800 km ultra-endurance bicycle race; the Race Across AMerica (RAAM)" — *Journal of Sports Science & Medicine, 12:481-488*. ⚠ Four-man team. Grounds `42-ultra-mtb-endurance.md`.
- **~ Maunder E. et al. (2021)** — "The importance of 'durability' in the physiological profiling of endurance athletes" — *Sports Medicine, 51*. Author list unconfirmed. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Hamilton K. et al. (2024)** — "Durability of the moderate-to-heavy-intensity transition is related to the effects of prolonged exercise on severe-intensity performance" — *European Journal of Applied Physiology, 124(8):2427-2438*. ⚠ n=13. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Hunter B. et al. (2025)** — "Durability as an index of endurance exercise performance: methodological considerations" — *Experimental Physiology*. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Leo P. et al. (2024)** — "The influence of high-intensity work on the record power profile of under-23, pro team, and World Tour cyclists" — *International Journal of Sports Physiology and Performance, 19(6):545-549*. ⚠ Pro road. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Manunzio C. et al. (2016)** — "Training intensity distribution and changes in performance and physiology of a 2nd place finisher team of the Race Across America over a 6 month preparation period" — *Frontiers in Physiology, 7:642*. ⚠ n=4. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Impellizzeri F.M., Marcora S.M. (2007)** — "The physiology of mountain biking" — *Sports Medicine, 37(1):59-71*. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Abou Shoak M. et al. (2013)** — "Participation and performance trends in ultracycling" — *Open Access Journal of Sports Medicine, 4:41-51*. Grounds `42-ultra-mtb-endurance.md`.
- **✓ Podlogar T. et al. (2022)** — "Increased exogenous but unaltered endogenous carbohydrate oxidation with combined fructose-maltodextrin ingested at 120 g/h versus 90 g/h at different ratios" — *European Journal of Applied Physiology, 122(11):2393-2401*. ⚠ n=11, lab. Grounds `42-ultra-mtb-endurance.md`.
- **⚠ Seiler K.S., Jøranson K., Olesen B.V., Hetlelid K.J. (2013)** — "Adaptations to aerobic interval training: interactive effects of exercise intensity and total work duration" — *Scand J Med Sci Sports*. 4 x 4, 4 x 8, 4 x 16 min in trained cyclists; outcomes read from a secondary summary. Grounds `48`.
- **⚠ Baron B. et al. (2003)** — "Maximal lactate steady state does not correspond to a complete physiological steady state" — *Int J Sports Med*. Eight trained cyclists, 30 min at MLSS; abstract-level. Grounds `48`.
- **⚠ Rønnestad B.R., Hansen J., Vegge G., Tønnessen E., Slettaløkken G. (2015)** and **Rønnestad B.R., Hansen J., Nygaard H., Lundby C. (2020)** — short (3 x 13 x 30 s/15 s) vs effort-matched long intervals in cyclists — *Scand J Med Sci Sports*; abstract-level. Grounds `48`.
- **✓ Sylta Ø. et al. (2016)** — "The effect of different high-intensity periodization models on endurance adaptations" — *Med Sci Sports Exerc*. 63 cyclists, 12 weeks, no difference by interval-duration order at matched load. Grounds `48`.

## Recovery, sleep & HRV

- **✓ Driller M., Leabeater A. (2023)** — "Fundamentals or Icing on Top of
  the Cake? A Narrative Review of Recovery Strategies and Devices for
  Athletes" — *Sports (Basel)*, 11(11):213. Narrative review classifying
  recovery modalities by evidence strength; concludes sleep, nutrition, and
  periodization are the evidence-backed foundation — many recovery
  *devices* (foam rolling, cryotherapy, photobiomodulation) lack strong
  support and shouldn't be prioritized over fundamentals. `[ADAPTED:
  general-endurance]`, Confidence: medium (narrative, not systematic,
  review).
- **✓ Braun-Trocchio R., Graybeal A.J., Kreutzer A., et al. (2022)** —
  "Recovery Strategies in Endurance Athletes" — *Journal of Functional
  Morphology and Kinesiology*, 7(1):22. Survey (not an efficacy trial) of
  264 endurance athletes across 11 sports: hydration, nutrition, sleep, and
  rest are the most-used/most-trusted recovery practices. Descriptive
  only — cite as color for what practitioners prioritize, not as proof any
  practice works.
- **✓ Moore E., Fuller J.T., Buckley J.D., Saunders S., Halson S.L.,
  Broatch J.R., Bellenger C.R. (2022)** — "Impact of Cold-Water Immersion
  Compared with Passive Recovery Following a Single Bout of Strenuous
  Exercise on Athletic Performance in Physically Active Participants: A
  Systematic Review with Meta-analysis and Meta-regression" — *Sports
  Medicine*, 52(7):1667-1688. Meta-analysis: CWI improved muscular-power
  recovery, soreness, and CK after eccentric/high-intensity exercise, but
  was **not effective** at improving recovery of *endurance* performance at
  24h or 48h. `[ADAPTED: general-endurance]`, Confidence: medium-high.
- **✓ Hill J., Howatson G., van Someren K., Leeder J., Pedlar C. (2014)** —
  "Compression garments and recovery from exercise-induced muscle damage: A
  meta-analysis" — *British Journal of Sports Medicine*, 48:1340-1346.
  Small-to-moderate benefit for soreness/strength recovery (strongest in
  the 24h+ window), weaker/inconsistent for objective performance measures.
  `[ADAPTED: general-endurance]`, Confidence: low-medium (title/author/
  journal corroborated across independent secondary listings, not
  individually fetched full-text).
- **✓ Mah C.D., Mah K.E., Kezirian E.J., Dement W.C. (2011)** — "The
  Effects of Sleep Extension on the Athletic Performance of Collegiate
  Basketball Players" — *Sleep*, 34(7):943-950. 11 basketball players
  extended sleep toward ~10h/night for 5-7 weeks; sprint speed, free-throw/
  3-point accuracy, reaction time, and mood all improved. `[ADAPTED:
  general-endurance]`, Confidence: medium (single small-n team-sport
  study).
- **✓ Bonnar D., Bartel K., Kakoschke N., et al. (2018)** — "Sleep
  Interventions Designed to Improve Athletic Performance and Recovery: A
  Systematic Review of Current Approaches" — *Sports Medicine*, 48(3):
  683-703. Systematic review: sleep *extension* is the most consistently
  beneficial intervention for performance/recovery; napping and sleep-
  hygiene education produce mixed results. `[ADAPTED: general-endurance]`,
  Confidence: high (review-level).
- **✓ Kiviniemi A.M. et al. (2007)** — "Endurance training guided
  individually by daily heart rate variability measurements" — *European
  Journal of Applied Physiology*, 101(6):743-751. 26 moderately-fit males,
  4 weeks; HRV-guided training (hard only on stable/rising-HRV days, easy/
  rest below a rolling-mean-minus-SD threshold) improved maximal running
  velocity more than a predefined program. `[ADAPTED: running]`,
  Confidence: medium (small n, 4 weeks; foundational, frequently-replicated
  protocol design).
- **✓ Vesterinen V., Nummela A., Heikura I., Laine T., Hynynen E.,
  Botella J., Häkkinen K. (2016)** — "Individual Endurance Training
  Prescription with Heart Rate Variability" — *Medicine & Science in
  Sports & Exercise*, 48(7):1347-1354. 40 recreational runners, 8-week
  block; HRV-guided training produced greater aerobic-performance gains
  than a fixed program. `[ADAPTED: running]`, Confidence: medium.
- **✓ Javaloyes A., Sarabia J.M., Lamberts R.P., Plews D., Moya-Ramon M.
  (2020)** — "Training Prescription Guided by Heart Rate Variability Vs.
  Block Periodization in Well-Trained Cyclists" — *Journal of Strength and
  Conditioning Research*, 34(6):1511-1518. 20 well-trained cyclists, 8
  weeks; HRV-guided group improved VO2max, peak power, ventilatory
  thresholds, and 40-min TT more than block periodization. `[ADAPTED:
  cycling]`, Confidence: medium.
- **✓ Nuuttila O.-P., Kyröläinen H., Kokkonen V.-P., Uusitalo A. (2024)** —
  "Morning versus nocturnal heart rate and heart rate variability
  responses to intensified training in recreational runners" — *Sports
  Medicine - Open*, 10:120. 24 recreational runners, 3-week baseline plus
  a 2-week ~80%-training-load-increase block; compared a **morning
  orthostatic** HRV protocol (the same style Kiviniemi/Vesterinen/
  Javaloyes above used) against **nocturnal PPG-wearable** HRV in the same
  athletes. The two correlated at baseline but **diverged in their
  response to the training-load increase**; only the nocturnal signal
  correlated with subsequent 3000m performance change (r=0.63 HR,
  r=-0.50 LnRMSSD). `[ADAPTED: running]`, Confidence: medium — the key
  citation establishing that the Kiviniemi/Vesterinen/Javaloyes trio's
  morning-protocol thresholds were never validated on overnight
  (Oura-style) data; see `10-recovery-hrv.md`'s HRV-guided-load section.
- **✓ Saw A.E., Main L.C., Gastin P.B. (2016)** — "Monitoring the athlete
  training response: subjective self-reported measures trump commonly used
  objective measures: a systematic review" — *British Journal of Sports
  Medicine*, 50(5):281-291. 56-study systematic review: subjective and
  objective load-response measures generally did not correlate with each
  other, and subjective measures showed *greater* sensitivity/consistency
  in detecting acute and chronic training-load response. `[ADAPTED:
  general-endurance/multi-sport]`, Confidence: high — directly grounds
  `engine/swim_coach/load.py`'s `wellness_composite` as a legitimate
  primary signal, not a fallback for when HRV/objective data is
  unavailable.
- **✓ Collette R., Kellmann M., Ferrauti A., Meyer T., Pfeiffer M.
  (2018)** — "Relation Between Training Load and Recovery-Stress State in
  High-Performance Swimming" — *Frontiers in Physiology*, 9:845. 5 elite
  female swimmers, 17 weeks: session-RPE (particularly a distance-weighted
  variant) tracked recovery-stress state (Acute Recovery and Stress Scale)
  better than acute:chronic workload ratio (ACWR); individual baselines
  outperformed group-level thresholds. `[EVIDENCE: swim]`, Confidence: high
  for population/question match (n=5 is small, but purpose-built for this
  exact population and question) — swim-specific corroboration for
  `03-periodization.md`'s ACWR-is-weak caveat, currently sourced only from
  the running Garmin-RunSafe cohort.
- **✓ Bosquet L., Merkari S., Arvisais D., Aubert A.E. (2008)** — "Is heart
  rate a convenient tool to monitor over-reaching? A systematic review of
  the literature" — *British Journal of Sports Medicine*, 42:709-714.
  Systematic review/meta-analysis: overload training produced a real,
  moderate increase in resting heart rate on average, but the effect size
  was small-to-moderate — small enough that it can fall within resting
  HR's own day-to-day variability when read as a single number.
  `[ADAPTED: general-endurance]`, Confidence: medium-high (review-level;
  verified by title/author/journal/volume/pages search this session,
  summary only). Grounds `03-periodization.md`'s "RHR/HRV baseline
  deviation" section's choice to report a **trend-relative percentage
  against the athlete's own rolling baseline**, not a raw single-day RHR
  threshold.
- **✓ Kamandulis S., Juodsnukis A., Stanislovaitiene J., Zuoziene I.J.,
  Bogdelis A., Mickevicius M., Eimantas N., Snieckus A., Olstad B.H.,
  Venckunas T. (2020)** — "Daily Resting Heart Rate Variability in
  Adolescent Swimmers during 11 Weeks of Training" — *International
  Journal of Environmental Research and Public Health*, 17(6):2097. 22
  national-level adolescent swimmers (sprint/middle-distance), 11 weeks:
  day-to-day HRV alone had **limited value** for estimating an athlete's
  load/tolerance balance, but a consistent ~4.5% HRV **reduction** emerged
  after 3-5 **consecutive** high-volume (>6 km/day) training days, and HRV
  correlated inversely (r=-0.35, p<0.05) with large (>7 km/day) week-to-week
  training-load shifts. `[EVIDENCE: swim]`, Confidence: high for
  population/question match — verified by title/author/journal/DOI search
  this session, summary only (full text not fetched). The key swim-specific
  citation for `03-periodization.md`'s "RHR/HRV baseline deviation"
  section: HRV is a weak *daily* signal but a real one when read as a
  sustained deviation from the athlete's own baseline under materially
  increased or extended load — the taper/build-block monitoring context
  that function targets, not routine day-to-day noise.
- **✓ Bourdon P.C., Cardinale M., Murray A., Gastin P., Kellmann M., Varley
  M.C., Cable N.T. (2017)** — "Monitoring Athlete Training Loads: Consensus
  Statement" — *International Journal of Sports Physiology and
  Performance*, 12(Suppl 2):S2-161-S2-170. Multi-author, multi-discipline
  consensus framework recommending external-load and internal-load
  (subjective RPE-based *and* objective physiological) measures be
  combined as complementary signals, none treated as a standalone gold
  standard. Does not specify a numeric rule for resolving disagreement
  between measures. Verified by title/author/journal/volume search this
  session. See `17-wellness-load-integration.md`.
- **✓ Plews D.J., Laursen P.B., Stanley J., Kilding A.E., Buchheit M.
  (2013)** — "Training Adaptation and Heart Rate Variability in Elite
  Endurance Athletes: Opening the Door to Effective Monitoring" — *Sports
  Medicine*, 43(9):773-781. Narrative review formalizing a
  smallest-worthwhile-change (SWC) approach to HRV-guided training: a
  7-day rolling average of the natural log of rMSSD, with a "normal
  range" defined as that week's mean plus-or-minus 0.5 standard
  deviations — a day whose rolling average falls below the lower bound is
  read as a signal to train easy/rest rather than hard. Same
  morning-orthostatic-protocol lineage as the Kiviniemi/Vesterinen/
  Javaloyes trio already cited above — not validated on overnight/
  ring-style HRV. Verified by title/author/journal/volume/pages search
  this session. See `17-wellness-load-integration.md`.
- **✓ Halson S.L. (2014)** — "Monitoring Training Load to Understand
  Fatigue in Athletes" — *Sports Medicine*, 44(Suppl 2):S139-S147. Review
  concluding no single training-load marker is definitive; introduces an
  "uncoupling" concept — internal and external (or subjective and
  objective) load measures moving apart from their usual relationship is
  itself diagnostic of a fatigue state a single measure would miss —
  without giving a specific numeric threshold for either measure.
  Verified by title/author/journal/volume/pages search this session. See
  `17-wellness-load-integration.md`.
- **✓ Bellenger C.R., Fuller J.T., Thomson R.L., Davison K., Robertson
  E.Y., Buckley J.D. (2016)** — "Monitoring Athletic Training Status
  Through Autonomic Heart Rate Regulation: A Systematic Review and
  Meta-Analysis" — *Sports Medicine*, 46(10):1461-1486. Found resting HRV
  largely unaffected by overreaching in aggregate across the reviewed
  studies, and — the more important honest complication — functional
  overreaching sometimes produced HRV **increases** (parasympathetic
  hyperactivity) rather than decreases, with effect sizes for a
  resting-RMSSD increase overlapping between athletes who went on to
  improve (~0.58) and worsen (~0.26) subsequent performance. Verified by
  title/author/journal/volume/pages search this session, summary only
  (full text not fetched). See `17-wellness-load-integration.md`.
- **✓ Rebelo A., Bishop C., Thorpe R.T., Turner A.N., Gabbett T.J.
  (2026)** — "Monitoring Training Effects in Athletes: A Multidimensional
  Framework for Decision-Making" — *Sports Medicine*, 56(7):1603-1624.
  Current narrative review proposing a "Fatigue-Readiness-Adaptation
  continuum" and 2x2 "Monitoring Quadrants" (training load vs. well-being,
  training load vs. neuromuscular performance, neuromuscular performance
  vs. well-being) for contextual interpretation. Explicitly states no
  validated algorithmic rule exists for resolving disagreement between
  subjective and objective signals — recommends contextual practitioner
  judgment instead — and separately cautions against proprietary composite
  scores via its own "Minimal, Adequate, Accurate" framework, independently
  converging with this library's existing Oura-Readiness-exclusion stance
  (`10-recovery-hrv.md`). Verified by title/author/journal/volume/summary
  fetch this session. See `17-wellness-load-integration.md`.
- **✓ Flatt A.A., Esco M.R., Nakamura F.Y. (2018)** — "Association between
  Subjective Indicators of Recovery Status and Heart Rate Variability
  among Division-1 Sprint-Swimmers" — *Sports (Basel)*, 6(3):93. 17 male
  Division-1 NCAA sprint swimmers (5 Olympians), 4 weeks of daily
  ultra-short LnRMSSD plus a wellness questionnaire (sleep, fatigue,
  stress, mood, soreness): LnRMSSD was significantly higher on
  better-than-average sleep/fatigue/stress/mood days, and 15 of 17
  swimmers showed at least one significant individual-level relationship
  between LnRMSSD and a subjective variable — but muscle soreness showed
  **no** association with HRV in this population. `[EVIDENCE: swim]`.
  Verified by title/author/journal/volume/issue/article-number fetch this
  session. See `17-wellness-load-integration.md`.
- **✓ Flatt A.A., Hornikel B., Esco M.R. (2017)** — "Heart Rate Variability
  and Psychometric Responses to Overload and Tapering in Collegiate
  Sprint-Swimmers" — *Journal of Science and Medicine in Sport*,
  20(6):606-610. Collegiate sprint swimmers tracked across overload and
  taper training phases: cardiac-parasympathetic (HRV) and psychometric
  measures both shifted with training phase, corroborating each other at
  the phase (multi-week) level rather than the single-day level.
  `[EVIDENCE: swim]`. Verified by title/author/journal/volume/issue/pages
  search this session. See `17-wellness-load-integration.md`.
- **✓ Bulte K.R., Bruce L., Hammond K., Corrigan S.L., Main L.C. (2025)** —
  "Use of Heart-Rate Variability to Examine Readiness to Perform in
  Response to Overload and Taper in Swimmers" — *International Journal of
  Sports Physiology and Performance*, 20(7):918-924. 11 state- to
  international-level swimmers, 5 months of routine HRV/training/
  competition data leading into Tokyo 2020 Olympic trials: HRV tracked
  training-phase transitions (parasympathetic dominance in early taper,
  rising sympathetic activity approaching competition), more strongly in
  swimmers who went on to perform well. `[EVIDENCE: swim]`. Verified by
  title/author/journal/volume/issue/pages search this session. See
  `17-wellness-load-integration.md`.
- **✓ Nicolas M., Vacher P., Martinent G., Mourot L. (2016)** — "Monitoring
  Stress and Recovery States: Structural and External Stages of the Short
  Version of the RESTQ-Sport in Elite Swimmers Before Championships" —
  *Journal of Sport and Health Science*, 8(1):77-88. Validates the 36-item
  RESTQ-Sport subjective recovery-stress questionnaire in elite swimmers
  approaching championships (not combined with HRV in this particular
  study) — a richer, swim-validated subjective instrument than this
  project's current single-composite `wellness_composite`, noted here as a
  related-but-separate future angle, not evaluated further.
  `[EVIDENCE: swim]`. Verified by title/author/journal/volume/issue/pages
  fetch this session. See `17-wellness-load-integration.md`.

## Wearables & device validity

Oura-ring-specific validation research, curated for `10-recovery-hrv.md`'s
"Oura device trust" section. `Nuuttila et al. (2024)` (morning-vs-overnight
HRV protocol comparison) is grouped above with the HRV-guided-training
sources instead, since it's more directly a companion to Kiviniemi/
Vesterinen/Javaloyes than a device-accuracy study.

- **✓ Cao R., Azimi I., Sarhaddi F., Niela-Vilén H., Axelin A., Liljeberg
  P., Rahmani A.M. (2022)** — "Accuracy Assessment of Oura Ring Nocturnal
  Heart Rate and Heart Rate Variability in Comparison With
  Electrocardiography in Time and Frequency Domains: Comprehensive
  Analysis" — *Journal of Medical Internet Research*, 24(1):e27487. 35
  healthy adults, one home overnight recording each vs. a Shimmer3 chest-
  ECG reference; whole-night-average HR and rMSSD correlations both
  approached 1.0 (5-minute-window HR r=0.993, rMSSD r=0.915). Independent
  academic authorship (Turku/UC Irvine), no Oura affiliation found.
  Confidence: high for the whole-night-average unit specifically; authors
  themselves flag single-night, healthy-adults-only sample as a
  generalizability limit.
- **✓⚠ Kinnunen H., Rantanen A., Kenttä T., Koskimäki H. (2020)** —
  "Feasible assessment of recovery and cardiovascular health: accuracy of
  nocturnal HR and HRV assessed via ring PPG in comparison to medical
  grade ECG" — *Physiological Measurement*, 41:04NT01. **Conflict of
  interest:** Kinnunen was Oura's Chief Scientific Officer (2014-2021) at
  publication — manufacturer-affiliated research. Full text paywalled;
  specific effect sizes circulating online (r²=0.996 HR / r²=0.980 HRV)
  are **not confirmed** here and should not be cited as fact without a
  full-text read. Cite as corroborating-but-lower-weight only.
- **✓ Liang T., Yilmaz G., Soon C.-S. (2024)** — "Deriving Accurate
  Nocturnal Heart Rate, rMSSD and Frequency HRV from the Oura Ring" —
  *Sensors*, 24(23):7475. 114 participants (Oura Gen3), SOMNOtouch ECG
  reference, in-lab sleep studies, split younger (20-44y, n=92) vs. older
  (45-68y, n=22). At an 80% data-quality threshold: HR r=0.992-0.994;
  rMSSD r=0.979 (younger)/0.937 (older). Over half of older participants
  exceeded 10% HRV error at the 5-minute level; the 80% quality filter
  rejected ~30-35% of nights outright. Independent academic authorship.
  Confidence: high for whole-night rMSSD as a trend signal; explicitly
  flags age-related and short-window accuracy degradation.
- **✓ Dial M.B., Hollander M.E., Vatne E.A., Emerson A.M., Edwards N.A.,
  Hagen J.A. (2025)** — "Validation of nocturnal resting heart rate and
  heart rate variability in consumer wearables" — *Physiological
  Reports*, 13(16):e70527. 13 healthy adults, 536 nights, head-to-head:
  Oura Gen3/Gen4, Polar Grit X Pro, Garmin Fenix 6, WHOOP 4.0 vs. a Polar
  H10 chest-strap reference. Oura was the best-performing device tested
  for both RHR (CCC 0.97-0.98) and HRV (CCC 0.97-0.99) — ahead of WHOOP
  and well ahead of the Garmin/Polar watches. Independent, multi-night,
  small n. Confidence: medium-high (small n, but only source found
  benchmarking Oura head-to-head against direct competitors).
- **✓⚠ de Zambotti M., Rosas L., Colrain I.M., Baker F.C. (2017)** — "The
  Sleep of the Ring: Comparison of the ŌURA Sleep Tracker Against
  Polysomnography" — *Behavioral Sleep Medicine*, 17(2):124-136. 41
  healthy adolescents/young adults, single in-lab PSG night, **first-
  generation Oura ring**. Total sleep time bias -1.3±21.7 min (88% of
  nights within a clinically satisfactory band); deep sleep significantly
  underestimated (~20 min, p=.004), REM significantly overestimated
  (~17 min, p=.034); specificity to detect wake only 48%. Independent
  (SRI International/Stanford-affiliated). **Major caveat:** superseded
  hardware generation — stage-detail findings should not be assumed to
  transfer unchanged to current rings.
- **✓⚠ Svensson T., Madhawa K., NT H., Chung U., Kishi Svensson A.
  (2024)** — "Validity and reliability of the Oura Ring Generation 3
  (Gen3) with Oura sleep staging algorithm 2.0 (OSSA 2.0) when compared
  to multi-night ambulatory polysomnography" — *Sleep Medicine* (2024).
  96 participants, ages 20-70, multi-night ambulatory PSG, current
  hardware + algorithm. Title/authors/journal corroborated (a published
  comment-and-response pair confirms the study drew scientific scrutiny),
  but full text paywalled — secondary sources describe "good agreement
  with PSG for global sleep measures and light/deep sleep," recorded here
  as an **unverified qualitative characterization only**, not a confirmed
  figure.
- **✓⚠ Maijala A., Kinnunen H., Koskimäki H., Jämsä T., Kangas M.
  (2019)** — "Nocturnal finger skin temperature in menstrual cycle
  tracking: ambulatory pilot study using a wearable Oura ring" — *BMC
  Women's Health*, 19:150. Small pilot (n=22 women); nocturnal skin
  temperature differed 0.30°C between follicular/luteal phases (vs.
  0.23°C oral-thermometer, skin-vs-oral r=0.563); best ovulation-detection
  variant ~83% sensitivity within a fertile window. **Conflict of
  interest:** Kinnunen (Oura's then-CSO) co-authored. Authors themselves
  call it a pilot needing larger validation.
- **✓⚠ Thigpen N., Patel S., Zhang X. (2025)** — "Oura Ring as a Tool for
  Ovulation Detection: Validation Analysis" — *Journal of Medical
  Internet Research*, 27:e60667. **Conflict of interest — significant:**
  all three authors are Oura Health employees (disclosed in the paper);
  reference standard is self-reported home LH-test results from Oura's
  own commercial user base, not a lab-confirmed standard. 1,155 ovulatory
  cycles, 964 users; temperature-based algorithm detected 96.4% of
  ovulations at 1.26-day average error vs. 3.44 days for calendar-based
  estimation. Treat direction as plausible, heavily discount precision of
  the specific percentages given the conflict of interest.
- **✓ Alzueta E., de Zambotti M., Javitz H., et al. (2022)** — "Tracking
  Sleep, Temperature, Heart Rate, and Daily Symptoms Across the Menstrual
  Cycle with the Oura Ring in Healthy Women" — *International Journal of
  Women's Health*, 14:491-503. 26 healthy women, one full cycle each;
  nocturnal HR rose mid-/late-luteal (p=.001), distal skin temperature
  showed the expected biphasic pattern (p=.05). Independent (de Zambotti
  group, no Oura employees). Observational/descriptive — no hormone assay
  collected — not a diagnostic-accuracy validation.
- **✓ Doherty C., Baldwin M., Lambe R., Burke D., Altini M. (2025)** —
  "Readiness, recovery, and strain: an evaluation of composite health
  scores in consumer wearables" — *Translational Exercise Biomedicine*,
  2(2):128-144. Systematic review of 14 composite readiness/recovery/
  strain scores across 10 wearable manufacturers (Oura's Readiness/
  Resilience, Garmin's Body Battery/Training Readiness, WHOOP's Recovery/
  Strain, Polar's Nightly Recharge, and others included). Found none of
  the manufacturers publish exact scoring formulas/weights, and this
  class of proprietary composite score generally lacks independent
  peer-reviewed validation. Title/authors/journal corroborated across
  three independent listings; full publisher text not directly fetched,
  so the characterization above is drawn from consistent secondary
  summaries. **Informs directly:** `10-recovery-hrv.md`'s Readiness-score
  section — the composite should not drive plan decisions; use raw
  HRV/RHR/sleep instead.

**Rejected/unverifiable, not cited above:** Oura's own marketing blog post
summarizing Dial et al. 2025 (cite Dial directly, not the blog); an
aggregator claim linking Oura temperature deviation to Kinsa QuickCare
oral-thermometer readings (untraceable to a primary source); Marco Altini's
Substack commentary on motion-artifact HRV (Altini is a legitimate
researcher and a Doherty et al. 2025 co-author, but a Substack post isn't a
citable primary source — the underlying point is already covered by Cao
2022 and Liang 2024's own discussion sections); viral "15.6%/74% HRV drop
after drinking" figures attributed to Oura/WHOOP user data (no traceable
primary study found).

## Plan-authoring limits (grounds `36-plan-authoring-limits.md`)

Dossier: `research-dossiers/2026-09-27-planning-limits.md`, including its
own orchestrator correction on the swim-taper question (Q4).

- **✓ Hottenrott L., Möhle M., Feichtinger S., Ketelhut S., Stoll O., Hottenrott K. (2022)** — "Performance and Recovery of Well-Trained Younger and Older Athletes during Different HIIT Protocols" — *Sports*, 10(1):9. Grounds `36`.
- **~ Reaburn P.R.J., Doering T.M., Borges N.R. (2019)** — "Masters athletes take longer to recover from high intensity exercise than training-matched younger athletes" — *J Sci Med Sport*, 22(Suppl 2):S32-S33 (conference abstract, not full peer review). Grounds `36`.
- **✓ Bacon A.P., Carter R.E., Ogle E.A., Joyner M.J. (2013)** — "VO2max Trainability and High Intensity Interval Training in Humans: A Meta-Analysis" — *PLoS ONE*, 8(9):e73182. Grounds `36`.
- **✓ Cove B. et al. (2024)** — "The effect of training distribution, duration, and volume on VO2max and performance in trained cyclists" — *J Sci Med Sport*, 28:423-434. Grounds `36`.
- **✓ Valenzuela P.L., Muriel X., van Erp T., et al. (2022)** — "The Record Power Profile of Male Professional Cyclists" — *Int J Sports Physiol Perform*, 17(5):701-710. Grounds `36`.
- **✓ Rogers M.A., Hagberg J.M., Martin W.H., Ehsani A.A., Holloszy J.O. (1990)** — "Decline in VO2max with aging in master athletes and sedentary men" — *J Appl Physiol*, 68(5):2195-2199. 8-year longitudinal: masters ~5.5%/decade decline vs. sedentary ~12%/decade. Primary anchor for `36`'s decline-rate constant.
- **✓ Tanaka H., Seals D.R. (2008)** — "Endurance exercise performance in Masters athletes: age-associated changes and underlying physiological mechanisms" — *J Physiol*, 586(1):55-63. Grounds `36`.
- **✓ Pimentel A.E., Gentile C.L., Tanaka H., Seals D.R., Gates P.E. (2003)** — "Greater rate of decline in maximal aerobic capacity with age in endurance-trained than in sedentary men" — *J Appl Physiol*, 94(6):2406-2413. Contradicts Rogers 1990's framing (cross-sectional vs. longitudinal); flagged honestly in `36`, not resolved.
- **✓ Hellard P., Avalos M., Hausswirth C., Pyne D., Toussaint J.F., Mujika I. (2013)** — "Identifying Optimal Overload and Taper in Elite Swimmers over Time" — *J Sports Sci Med*, 12(4):668-678. A predefined 3-week-overload + 3-week-taper window, NOT a taper-length comparison — does not itself establish 3 weeks as optimal. Grounds `36`'s taper-length honesty note.
- **✓ Inoue A., Bunn P.d.S., do Carmo E.C., Lattari E., da Silva E.B. (2022)** — "Internal Training Load Perceived by Athletes and Planned by Coaches: A Systematic Review and Meta-Analysis" — *Sports Med Open*, 8:35. Grounds `36`'s easy-day RPE-drift caution.

## Practical / non-journal resources

These are web resources rather than journal citations, so their URLs are the
resource itself and are kept.

- Santa Barbara Channel Swimming Association — channel/marathon-swim training
  guidance: <https://santabarbarachannelswim.org/training>
- U.S. Masters Swimming — Terry Heggy — "What Swimmers Should Know When
  Returning After a Long Layoff":
  <https://www.usms.org/fitness-and-training/articles-and-videos/articles/what-swimmers-should-know-when-returning-after-a-long-layoff>.
  No percentage/yardage target given. Grounds `35`.
- TrainingPeaks — "Calculating Swimming TSS Score" (confirmed by direct
  fetch this session): documents cubing (not squaring) the intensity
  factor for swim-specific Training Stress Score, with a stated physical
  rationale. Source for `engine/swim_coach/load.py`'s
  `SWIM_TSS_INTENSITY_EXPONENT = 3.0`:
  <https://www.trainingpeaks.com/learn/articles/calculating-swimming-tss-score/>
- TrainingPeaks — "Aerobic Decoupling (Pw:Hr and Pa:HR) and Efficiency
  Factor (EF)" help-centre article, plus the companion "Aerobic Decoupling"
  coach-blog guides (web-searched, not direct-fetched, this session; the
  metric definition is convergently described across all of them plus
  independent practitioner sources): the first-half-EF vs second-half-EF
  decoupling calc is meaningful only for a **sustained steady effort over
  ~20 minutes** and is explicitly **not** to be used on interval, group-
  ride, race, "variable, stop-start or all-out" efforts. Grounds
  `interval_analysis.tightened_decoupling` and its
  `TIGHTENED_DECOUPLING_MIN_WORKING_FRAC = 0.5` working-samples-only gate
  (see `11-workout-analytics.md`, "Tightened aerobic decoupling"). Kept a
  practical resource, not `[EVIDENCE]`/`[ADAPTED]` — a platform help doc,
  not a peer-reviewed source.
- American Heart Association — "All About Heart Rate": commonly-cited
  ~60-100 bpm normal adult resting-heart-rate range. Source for
  `engine/swim_coach/load.py`'s `HR_REST_GENERIC_FALLBACK_BPM = 60.0`
  (the athlete-never-logged-one fallback, deliberately the top of this
  range — see that constant's comment for why):
  <https://www.heart.org/en/health-topics/high-blood-pressure/the-facts-about-high-blood-pressure/all-about-heart-rate-pulse>
- PurplePatch Fitness — open-water pacing tips:
  <https://www.purplepatchfitness.com/freetrainingtips/triathlon-open-water-swimming-tips-and-strategies>
- Fueling technique ("bottle on a string"):
  <https://www.youtube.com/watch?v=41c61sus4Xg>
- Ric Stern / CycleCoach.com — "Ramp Testing" (blog, 2019-01-13) and his own
  bio page (confirmed by direct fetch this session): source for the
  72-77%/75% MAP-to-threshold-power ("FTP") conversion figure
  `engine/swim_coach/plan.py`'s `BIKE_RAMP_TEST_FTP_FROM_BEST_1MIN_FRACTION
  = 0.75` cites -- see `24-cycling-periodization-intervals.md`'s "Ramp test
  protocol and FTP formula" section for the full writeup, including why
  this is graded a practical resource rather than `[EVIDENCE]`/`[ADAPTED]`
  (no peer-reviewed journal source for this specific figure could be
  located despite an extensive search this session):
  <https://www.cyclecoach.com/blog/2019/1/13/ramp-testing> and
  <https://www.cyclecoach.com/ric-stern>
- Roadman Cycling — "How to Do a Ramp Test for FTP" (confirmed by direct
  fetch this session): source for `plan.py`'s ramp-test protocol constants
  (`BIKE_RAMP_TEST_START_WATTS_DEFAULT = 100.0`,
  `BIKE_RAMP_TEST_STEP_WATTS_PER_MIN = 20.0`) and the worked 320W-best-1min
  -> 240W-FTP example `tests/unit/test_plan.py`'s
  `test_ftp_from_ramp_test_applies_75_percent_of_best_1min_power` checks
  against:
  <https://roadmancycling.com/answers/how-to-do-a-ramp-test>
- TrainerDay — "TEST 2x20 FTP Intervals" workout template (confirmed by
  direct fetch this session): source for `plan.py`'s 2x20-test protocol
  constants (`BIKE_2X20_TEST_WARMUP_MIN = 10.0`,
  `BIKE_2X20_TEST_RECOVERY_MIN = 10.0`, `BIKE_2X20_TEST_COOLDOWN_MIN =
  15.0`) — see `28-bike-ftp-test-protocols.md` for the full writeup,
  including the corroborating CTS 8-minute-test recovery convention and the
  divergent Endurance Nation variant explicitly not adopted:
  <https://app.trainerday.com/workouts/test-2x20-ftp-intervals>
- Chris Carmichael / CTS, via trainright.com — "FTP Tests: How to perform
  20-Minute, 8-Minute, and Ramp Tests" (confirmed by direct fetch this
  session): source for the CTS/TrainerRoad 8-minute two-effort test's own
  10-minute-recovery and "average vs. higher-of-two" formula conventions,
  which `28-bike-ftp-test-protocols.md`'s `ftp_from_2x20_test` reasoning
  extends to the 20-minute case:
  <https://trainright.com/ftp-tests-how-to-perform-20-minute-8-minute-and-ramp-tests/>
- TrainerRoad — "FTP Testing: Tips & Strategy to Prepare for Your Next FTP
  Test" blog post (confirmed by direct fetch this session): source for the
  2x20 test's "start controlled, don't blow up in the first 5 minutes"
  pacing-cue text on `_bike_2x20_test_structure`'s trailing "Why:" step:
  <https://www.trainerroad.com/blog/ftp-assessment-tips/>
- TrainerRoad — company blog/forum material on **AI FTP Detection**
  (analyzes completed workouts) vs. **AI FTP Prediction** (forward-
  projects up to 28 days from the *planned* calendar) — confirmed by
  direct fetch this session, cross-checked across two independent pages.
  A brief, honestly-caveated aside in `29-ftp-threshold-change-modeling.md`,
  not that file's focus: TrainerRoad's own first-party account of how its
  algorithmic estimators work, not peer-reviewed or independently audited.
  Key points: Prediction is explicitly, by design, sensitive to swapping a
  scheduled hard workout for an easier one ("Trade a hard workout for a
  big weekend group ride and see how it affects... predicted FTP" —
  "Introducing TrainerRoad AI"); Detection recalibrates around a "level 3"
  completed-threshold-workout baseline (below level 3: FTP decrease;
  4-6: increase — "A Data Driven Explanation of the Latest Updates to AI
  FTP Detection," corroborated independently by a founder forum quote in
  "Metrics on new AI FTP Detection + TrainerRoad AI"); no published
  accuracy/error margin exists for either feature's single-reading
  trustworthiness ("TrainerRoad AI FTP Prediction FAQ"); real user-reported
  swing magnitudes on a single Detection recalibration ("Why is my AI FTP
  Detection lower?" forum thread) range from -4.3% to -9.3% —
  <https://www.trainerroad.com/blog/introducing-trainerroad-ai/>,
  <https://www.trainerroad.com/blog/a-data-driven-explanation-of-the-latest-updates-to-ai-ftp-detection/>,
  <https://www.trainerroad.com/forum/t/why-is-my-ai-ftp-detection-lower/110205>
- Roadman Cycling — interview with Joe Friel (August 2025), on his
  A/B/C-priority race-classification system (confirmed by direct fetch
  this session): "Friel retained the A-, B- and C-priority system. His
  concern was not that every rider must race only once; it was that
  treating every event as an A race makes a real peak difficult," and "one
  A-priority event as the clearest option, two as possible when separated
  by several months or placed back-to-back, and three as increasingly
  difficult." The article's own framing, quoted directly rather than
  smoothed over: "That is Friel's coaching position in this interview. It
  should not be rewritten as a physiological law." Source for
  `31-multi-race-season-periodization.md`'s graduated per-race depth
  design and `engine/swim_coach/plan.py`'s `MINI_TAPER_WEEKS`/
  `B_TIER_MAX_DEDICATED_WEEKS` (a B/C-priority race never grows a full
  peak/taper). Not itself Friel's published book (*The Cyclist's Training
  Bible*) — a secondary-source interview restating his coaching position,
  the practical-resource tier this repo already gives Ric Stern's ramp-test
  figure above:
  <https://roadmancycling.com/blog/joe-friel-perfect-cycling-training-week>
- Simple Endurance Coaching (Paul Warloski — USA Cycling Level 1 Advanced
  Certified Coach, RRCA Running Coach, TrainingPeaks Level 2 Coach) —
  "Why is Periodization in Masters Cyclocross So Important in Your
  Training Plan" (confirmed by direct fetch this session). A real,
  credentialed practitioner's cyclocross-specific season-planning advice
  ("Decide whether you want to be good all season or you want to peak for
  end-of-the-season championships. It's tough to do both"; mid-week
  sharpening; rebuilding endurance between race blocks) — but genuinely
  thin as evidence: a coaching blog post, not a peer-reviewed or even
  cyclocross-specific research source, and it does not itself discuss
  A/B/C race tiering or give a quantified tune-up-taper depth. Kept as an
  honest record that CX-specific literature was searched for and found
  thin (see `31-multi-race-season-periodization.md`'s own "what's not
  resolved" section) — not cited as grounding for any specific number:
  <https://simpleendurancecoaching.com/why-is-periodization-in-masters-cyclocross-so-important-in-your-training-plan/>
- Maryland USA Powerlifting — "Periodization and the Annual Training Plan
  – Part One" (confirmed by direct fetch this session): the secondary
  source used to verify Bompa T.O. (1999)'s mono-/bi-/tri-cyclical
  annual-plan model (the primary text itself was not freely available to
  fetch directly this session) — see the Bompa entry above, "Multi-race-
  season periodization." Quotes the specific edition/year directly
  ("Periodization: Theory and Methodology of Training, Fourth Edition,
  Tudor O. Bompa, PhD, 1999") and states plainly "the more times an
  athlete is required to peak throughout the year, the more stress an
  athlete is likely to incur":
  <https://marylandpowerlifting.com/2008/04/11/periodization-and-the-annual-training-plan-part-one/>

Strength-technique demonstrations referenced by `plan.py`'s
`STRENGTH_EXERCISE_REFERENCE_URLS` — Rehab Hero, a physiotherapy exercise
library, showing how to perform each canned dryland exercise (not research
citations; no scientific claim attaches to these links):

- Internal rotation at 90° abduction:
  <https://www.rehabhero.ca/exercise/90-degrees-internal-rotation>
- External rotation at 90° abduction:
  <https://www.rehabhero.ca/exercise/90-degrees-external-rotation>
- Scapular punches: <https://www.rehabhero.ca/exercise/serratus-punch>
- Scapular retraction ("Ts"): <https://www.rehabhero.ca/exercise/prone-t-raise>
- Retraction with upward rotation ("Ys"):
  <https://www.rehabhero.ca/exercise/prone-y-raise>
- Goblet squat / bodyweight squat: <https://www.rehabhero.ca/exercise/goblet-squat>
- Single-leg Romanian deadlift (or bodyweight equivalent):
  <https://www.rehabhero.ca/exercise/single-leg-deadlift>
- Plank (or dead-bug core hold): <https://www.rehabhero.ca/exercise/plank>

---

## Tires, bike setup, clothing, bike fit (grounds `44`, `45`, `46`, `47`)

- **✓ Maier T., Müller B., Allemann R., Steiner T., Wehrlin J.P. (2019)** — Rim width, rolling resistance and off-road XC speed — *J Sports Sci* 37(7). `44`.
- **⚠ Bierman J. (2014)** — Tubeless vs latex vs butyl tube rolling resistance — Bicycle Rolling Resistance; drum test. `45`.
- **⚠ Slowman (2023)** — Tire Pressure Calculator Wars — Slowtwitch; source of Silca figures. `44`.
- **⚠ SRAM/Zipp; Schwalbe** — pressure calculator, hookless FAQ; manufacturers. `44`.
- **⚠ Heine J. (2015-2026)** — tire pressure, virtual elevation — Rene Herse; seller. `44`.
- **⚠ Evans J. (2021)** — How to choose the best cyclocross tyres (and set pressure) — BikeRadar. `44`.
- **⚠ Cahill L. (2023)** — Wide gravel tyres — BikeRadar; Lauf advertorial. `44`.
- **⚠ Zinn L. (2018, 2022)** — optimal gravel tire pressure; rolling-resistance testing FAQ — Velo. `44`.
- **⚠ Verhoff T. (2025)** — Tire Pressure Testing for Unbound Gravel — Silca; seller. `44`.
- **⚠ Silca (undated)** — calculator and aero guides; seller. `44`.
- **⚠ Jordan R. (2009)**; **Campbell J. (2024)** — Chung method blogs. `44`.
- **⚠ Barrett W. (2018)** — Group Test: 6 Tyre Pressure Gauges — Singletrack World. `44`.
- **⚠ Barber J. (2022)** — How to properly bed in MTB disc brakes — Singletracks. `45`.
- **⚠ SRAM; Park Tool** — brake pads, pad install, squeal case study, caliper alignment, wheel truing; manufacturer and tool-maker pages. `45`.
- **⚠ Kopecky G. (2019)** — Tubeless Sealant Tips and Strategy — Slowtwitch. `45`.
- **⚠ Kühnen R. (2025)** — Chain wax test, 16 chain waxes — TOUR magazine. `45`.
- **⚠ Patricio S. (2009)** — Preparing for a 24 Hour MTB Race, Part I — Singletracks. `45`.
- **⚠ Cyclocross Magazine (2015)** — Two tricks for a faster bike or wheel exchange in the cyclocross pit. `45`.
- **✓ Bini R.R., Bini A.F. (2018)** — Potential factors associated with knee pain in cyclists: a systematic review — *Open Access J Sports Med* 9. `45`.
- **✓ Galloway S.D., Maughan R.J. (1997)** — Ambient temperature and capacity for prolonged cycle exercise — *Med Sci Sports Exerc* 29(9). `46`.
- **✓ Valenzuela P.L. et al. (2022)** — Ambient temperature and field-based cycling performance in professional cyclists — *Int J Sports Physiol Perform*. `46`.
- **✓ Sawka M.N., Cheuvront S.N., Kenefick R.W. (2015)** — Hypohydration and human performance: environment and mechanisms — *Sports Med*. `46`.
- **✓ Racinais S. et al. (2015)** — Consensus recommendations on training and competing in the heat — *Br J Sports Med* 49(18). `46`.
- **✓ Wallace P.J. et al. (2024)** — Endurance capacity impairment in cold air, skin cooling to mild hypothermia — *J Appl Physiol* 136(1); abstract only. `46`.
- **✓ Castellani J.W., Young A.J. (2016)** — Human physiological responses to cold exposure — *Auton Neurosci* 196. `46`.
- **✓ Daanen H.A.M. (2003)** — Finger cold-induced vasodilation: a review — *Eur J Appl Physiol* 89(5). `46`.
- **✓ Defraeye T., Blocken B., Koninckx E., Hespel P., Carmeliet J. (2011)** — CFD of drag and convective heat transfer by cyclist body segment — *J Biomech* 44(9). `46`.
- **✓ Pyzocha N. (2020)** — Accidental hypothermia: Wilderness Medical Society guidelines — *Am Fam Physician*; summary, original not opened. `46`.
- **✓ Riera F. et al. (2021)** — Impact of a cold environment on professional cyclists: a pilot study — *Life* 11(12). `46`.
- **⚠ US National Weather Service; Garmin Edge manuals** — wind chill formula; temperature-reading note. `46`.
- **⚠ Walsh A. (2026)** — What to Wear Cycling at Every Temperature — Roadman Cycling; practitioner. `46`.
- **⚠ Boynton J. (2014)** — Racing Cyclocross in the Cold, Part 2 — TrainingPeaks; **Mayhew C. (2018)** — Cyclocross Magazine. `46`.
- **✓ Streisfeld G.M. et al. (2017)** — Relationship between body positioning, muscle activity, and spinal kinematics in cyclists with and without low back pain: a systematic review — *Sports Health*. `47`.
- **✓ Muyor J.M., Zabala M. (2016)** — Road cycling and mountain biking produces adaptations on the spine and hamstring extensibility — *Int J Sports Med* 37(1); catalogue abstract only. `47`.
- **✓ Barrajon et al. (2026)** — Effects of bike-fitting on lower back pain in cyclists: a systematic review — *Cureus* 18(1). `47`.
- **✓ Husband et al. (2024)** — Cycling position optimisation: a systematic review — *J Sports Sci* 42(15); abstract only. `47`.
- **✓ Bini R., Hume P., Croft J. (2011)** — Effects of bicycle saddle height on knee injury risk and cycling performance — *Sports Med* 41(6). `47`.
- **✓ Corbett, Bevins (2014)** — Differences in static and dynamic bike fit with 3D motion capture — *J Sci Cycling* 3(2); catalogue abstract only. `47`.
- **✓ Scoz R.D. et al. (2021)** — Validation of a 3D camera system for cycling analysis — *Sensors* 21(13). `47`.
- **~ Braeckevelt et al. (2019)** — The need for data-driven bike fitting: data study of subjective expert fitting — icSPORTS; conference abstract, not re-checked. `47`.

## Goal setting and feasibility (grounds `50`, `51`)

- **✓** Swann 2023 *Health Psychol Rev* SMART critique; Williamson/Swann/Bennett 2022 *Int Rev Sport Exerc Psychol* goal meta-analysis; Sheldon & Elliot 1999 *JPSP* self-concordance; Gollwitzer 1999 *Am Psychol*; Hardy/Jones/Gould 1996 book; Miller & Rollnick 2013 MI book; Tanaka & Seals 2008 *J Physiol*; Donato 2003 *J Appl Physiol*; Neal 2013 *J Appl Physiol*; Rønnestad 2014 *SJMSS*; Bacon 2013 *PLoS ONE*; Valenzuela 2022 *IJSPP* (abstracts only). `50`, `51`.
- **~** Oettingen WOOP titles, Joyner 1993, Mujika & Padilla 2000 Part I, Jones & Carter 2000, Lepers 2016 figures are secondary or abstract-level; TrainerRoad/Garmin tables are vendor data. `50`, `51`.

## Corrections log

Provenance of the fixes applied while curating this list:

1. **Formosa (78-km case study)** — corrected the taper/volume figures:
   actual paper is ~15–70 km/week and a ~3-week / ~43% taper, not
   "95 km/week, 4-week / 25% linear." Engine constants in `plan.py` that cite
   this source for taper length/decay need re-citing.
2. **Knechtle (120-km swim)** — removed the embellished biomarker claims
   (">400% CK," "severe catabolic state"); the real case kept most biomarkers
   within normal range. Kept only a general "extended recovery" takeaway as
   coach judgment.
3. **Shaw (2014)** — relabeled from "ISSN Position Stand" to its true form, an
   IJSNEM review.
4. **Kato H. et al. (2016)** — upgraded from `~` (not individually verified)
   to `✓`: paper fetched directly from the publisher (PLOS ONE) and
   confirmed; the placeholder description ("protein ingestion for
   ultra-endurance recovery," not individually verified) is replaced with
   the real finding (endurance-trained runners, EAR 1.65 g/kg/day / RDA
   1.83 g/kg/day). Also corrects a separate, unverified characterization
   that had called this paper "ultramarathon-specific" — the actual study
   protocol is a 3-day/35 km training block plus a 20 km test run, not an
   ultramarathon.
5. **Smith & Thomas (Hilaris) demoted** (2026-07-13, `08-ultra-feeding.md`
   pass): the `⚠` entry above is no longer cited anywhere — its ground
   (open-water swim feeding/nutrition) is now covered by verified sources
   (Martinez-Sanz 2024, Shaw 2014, Wagner 2012, Cox 2002) added in the same
   pass, and the predatory-publisher caveat found nothing to rehabilitate
   the original entry.
6. **Dry-land shoulder-strengthening RCTs (2026-07-28, "Injury & training
   load")**: the generic "reduced shoulder pain / injury incidence" line
   was replaced with three individually-verified, named RCTs (Hibberd
   2012, Manske 2015, Tavares et al. 2025) and the wording corrected to
   the more accurate framing these trials actually support: rotator-cuff
   strength/balance improvement and in-season imbalance prevention, with
   pain/injury-incidence reduction as a weaker, mixed downstream inference
   (Hibberd found no between-group strength difference; Manske found
   soreness not significantly different between groups) — same
   honest-correction spirit as the Formosa note above. Also added Mujika &
   Padilla (2000, Parts I & II) for the detraining/return-from-layoff
   framing, and (in "Swimming — CSS, pacing & performance") McGowan et al.
   (2015), González-Ravé et al. (2021), and Pla et al. (2019) for
   `14-swim-set-structure.md`'s warm-up-efficacy and base->build
   intensity-distribution claims. See
   `research-dossiers/2026-07-28-strength-programming.md` and
   `research-dossiers/2026-07-28-swim-set-structure.md`.
7. **Cox (2010), St-Onge (2018), Zhou (2026)** re-verified, upgraded `~` ->
   `✓` (2026-09-24); Zhou's year corrected from 2025.
8. **Plan-authoring-limits dossier (2026-09-27)**: added the "Plan-authoring
   limits" section above for `36-plan-authoring-limits.md`. Note the
   orchestrator's own correction to the dossier's initial Q4 read: `Hellard
   et al. (2013)` studied a PREDEFINED 3-week-overload + 3-week-taper
   window and did not compare taper lengths against each other — it does
   not establish a 3-week taper as optimal, only that a predefined 3-week
   window worked as designed. `36` states this plainly rather than citing
   Hellard as "3 weeks is evidence-backed."
- **~ Bishop D. (2003)** — "Warm up II: performance changes following active warm up and how to structure the warm up" — *Sports Medicine* 33(7); cited from memory in `38`, not source-checked.
- **~ Burnley M., Doust J.H., Jones A.M. (2002)** — prior heavy exercise and VO2 kinetics — cited from memory in `38`, title not source-checked.
