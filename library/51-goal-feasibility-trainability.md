# Goal feasibility: sport ceilings, trainability, and the band thresholds

**UNREVIEWED**: agent-authored per `00-conventions.md`. Records and papers
were checked by web search on 2026-12-05 (sources named in each block);
anything not confirmed is marked "unverified". Needs Andrew's human review
before the engine treats these as settled constants.

Evidence base for IDEA 010 Phase 2b's `goal_feasibility` checker. A goal is
judged against two independent limits: (1) the sport ceiling (a human limit,
a hard rail requested by Andrew) and (2) the athlete's own progression limit.
Cross-refs `50-goal-setting.md` (how the result is spoken),
`35-return-from-layoff.md` (rebuild ramp), `29-ftp-threshold-change-modeling.md`
(FTP change), `28-bike-ftp-test-protocols.md` (what "FTP" means).

## Sport ceilings: running, swimming, cycling records

Records change; the engine should store the date checked. Marks below are as
read on 2026-12-05 from World Athletics (via its ratification press releases
and the Wikipedia list that mirrors it), World Aquatics (via press and
Guinness/Swimming World tables, not the World Aquatics site itself) and UCI
(via UCI press releases).

| Event | Men | Women |
|---|---|---|
| Marathon | 1:59:30 Sawe, London, 26 Apr 2026 | 2:09:56 Chepng'etich, Chicago, 13 Oct 2024 (stands despite a later doping ban; women-only 2:15:41 Assefa, London 2026, pending) |
| Half marathon | 56:51 Kejelcha, Buenos Aires, 23 Aug 2026 | 1:02:52 Gidey, Valencia, 24 Oct 2021 (mixed race; women-only mark ~1:05:15, ratification unverified) |
| 10 km road | 26:31 Kejelcha, Castellon, 16 Feb 2025 | 28:46 Ngetich, Valencia, 14 Jan 2024 (mixed race) |
| 10,000 m track | 26:11.00 Cheptegei, 2020 | 28:54.14 Chebet, 25 May 2024 |
| 5000 m track | 12:35.36 Cheptegei, 2020 | 13:58.06 Chebet, 5 Jul 2025 |
| Mile | 3:42.66 Kerr, London, 18 Jul 2026 | 4:07.64 Kipyegon 2023 per older list (4:06.91 at the 2025 Breaking4 event carries an unexplained footnote; treat as unratified; unverified) |
| Swim 1500 m free LC | 14:26.79 Liebmann, 15 Aug 2026 (press-reported, ratification unverified) | 15:20.48 Ledecky, 16 May 2018 |
| Swim 400 m free LC | 3:39.96 Martens, 12 Apr 2025 | 3:54.18 McIntosh, 7 Jun 2025 (Guinness; Swimming World lists 3:54.28, official mark unverified) |
| Swim 10 km open water | no official world record exists (unverified: none found); use pool-derived pace x conditions factor, see `05` | same |
| Cycling UCI hour record | 56.792 km Ganna, 8 Oct 2022 | 50.455 km Bussi, 10 May 2025 |

`[ADAPTED: running] Confidence: medium-high.` The running rows are native to
a runner, so for this (cycling-primary) athlete they are used as human-limit
ceilings, not as training evidence. The caution that the men's marathon mark
fell below two hours only in April 2026 means any stored ceiling can age out:
the checker should treat "within 1% of the stored record" as already
beyond-ceiling, and show the date checked. **Test:** compare stored marks to
the World Athletics records page before each season; a changed record moves
the ceiling, never the athlete's history.

`[EVIDENCE: swim] Confidence: medium.` The swim rows come from press and
tables rather than World Aquatics itself, and two figures conflict or are
unratified (flagged above). **Test:** if a stored swim ceiling is more than
2% faster than the athlete's own best, expect the ceiling never to bind.

`[EVIDENCE: cycling]` The UCI hour record: Ganna 56.792 km (UCI Hour Record,
Grenchen, 8 Oct 2022) and Bussi 50.455 km (Aguascalientes, 10 May 2025), per
UCI press releases. A track-hour distance is aerodynamic, not a power
number; this file does not convert it to watts (unverified conversion).

### Cycling power ceilings

`[EVIDENCE: cycling] Confidence: medium.` The best-documented elite
profile source found is `Valenzuela et al. (2022)`, "The Record Power
Profile of Male Professional Cyclists: Normative Values Obtained From a
Large Database", *International Journal of Sports Physiology and
Performance* (144 professional cyclists, 129,262 files, 8 years); its
abstract reports general-classification contenders have the highest relative
power for efforts of 1 to 240 minutes, but the abstract gives no numeric
W/kg, so exact values here are unverified. Press and coach analyses of 2024
Tour de France climbs (secondary, one analyst's calculation) put elite
sustained climbing at roughly 6.0-6.9 W/kg for 30-40 minutes, with about
6 W/kg for a one-hour effort quoted for professionals. `Allen & Coggan
(2010)`, *Training and Racing with a Power Meter*, is the origin of FTP
W/kg category tables; Garmin's published adaptation puts the top
"Superior" band at 5.05 W/kg and above for men and 4.30 for women. The
original book's world-class thresholds were not confirmed.

`Coach judgment:` engine ceiling constants for FTP (about 60-minute power):
men 6.5 W/kg, women 5.7 W/kg, scaled for age below. The women's number is
unsourced (no verified women's pro profile found) and is the least reliable
constant in this file. **Test:** an athlete whose own best FTP/kg already
exceeds 85% of the ceiling is an "elite case" and may exceed the table.

## Age adjustment of ceilings

`[ADAPTED: general-endurance] Confidence: medium.` `Tanaka & Seals (2008)`,
"Endurance exercise performance in Masters athletes: age-associated changes
and underlying physiological mechanisms", *Journal of Physiology*: peak
endurance running performance is maintained to about age 35, then declines
modestly until 50-60, with progressively steeper declines after; the paper
gives VO2max decline of about 10% per decade in healthy sedentary adults
from about 25-30 and found the rate not clearly slower in habitual
exercisers. It gives no per-decade performance figure. Secondary sources
quote per-decade endurance performance declines of roughly 6-7% (running,
males to the late 50s, older work attributed to Joyner 1993, unverified) up
to 8-15% (ultra running to Ironman women, cited in `Lepers et al. (2016)`,
"Master Athletes Are Extending the Limits of Human Endurance", *Frontiers in
Physiology*). Swimming: `Donato et al. (2003)`, "Declines in physiological
functional capacity with age: a longitudinal study in peak swimming
performance", *Journal of Applied Physiology* (top-10 US Masters swimmers):
progressive decline to about 70 then quadratic; a later review (secondary)
quotes about 0.6% per year to 70-75. Cycling is described as declining less
than running and swimming, with no cycling figure verified.
**Test:** the athlete's own multi-year season-best FTP and race results by
age should fall inside these rates; a steeper drop points to training or
health, not age.

`Coach judgment:` age factor applied to ceilings and to expected gains
(`age_factor = performance retained vs. age 35`):
- age 35 or under: 1.00
- 35 to 60: 1 - 0.007 x (age - 35) (so 45 = 0.93, 55 = 0.86)
- 60 to 70: 0.825 - 0.012 x (age - 60)
- over 70: 0.705 - 0.02 x (age - 70)
The 0.7%/yr slope is a midpoint of the 0.6%/yr swim and 6-8%/decade run
figures above. Masters age-group records are not stored: the factor
substitutes (reference points seen, secondary and unverified: M45 road 5K
14:29 Castille 2017; M45 half marathon 1:01:28 Menjo 2024 per a Wikipedia
road list; official World Masters Athletics tables not retrieved).

## Trainability: realistic gain per year

`[ADAPTED: cycling] Confidence: medium.` Short-block studies in already
well-trained cyclists show real but bounded gains: `Neal et al. (2013)`,
"Six weeks of a polarized training-intensity distribution leads to greater
physiological and performance adaptations than a threshold model in trained
cyclists", *Journal of Applied Physiology*, found peak power output +8%
(polarized) vs +3% (threshold) in 12 men over 6 weeks, lactate threshold
+9% vs +2%; `Rønnestad et al. (2014)`, "Effects of 12 weeks of block
periodization on performance and performance indices in well-trained
cyclists", *Scandinavian Journal of Medicine & Science in Sports*, found VO2max
+8.8% (block) vs +3.7% (traditional) in 18 men over 12 weeks. These are
upper-end, short-block, lab-supervised results in small samples, not
sustainable annual rates, and peak power is not FTP.
**Test:** over a 12-week block with sustained load, the athlete's FTP gain
above 6% would be at the top of this range.

`[ADAPTED: general-endurance] Confidence: low-medium.` Training-status
dependence: a 2024 *Sports Medicine* review (secondary; title not
individually checked) reports the size of mitochondrial, capillary and VO2max
change is largely determined by initial fitness, with larger changes at lower
starting fitness; `Bacon et al. (2013)`, "VO2max Trainability and High
Intensity Interval Training in Humans: A Meta-Analysis", *PLoS ONE*,
pooled 334 subjects from 37 studies. `Jones & Carter (2000)`, "The effect of
endurance training on parameters of aerobic fitness", *Sports Medicine*,
describe continued gains in economy and lactate threshold in trained athletes
even where VO2max plateaus (read at abstract level). **Test:** an athlete's
second and third years of structured training should each show smaller FTP
gains than the first.

`Coach judgment:` vendor/forum data on FTP gain by experience (TrainerRoad,
methods unpublished, self-selected users): about 10-20% in year one, 5-10% in
year two, 1-3% a year in years three to five (a forum heuristic), and an
aggregated forum thread of 185 plan-phase results averaging about 8%. Vendor
data only; used only to cross-check the constants below.

`[ADAPTED: general-endurance] Confidence: medium.` Rebuild versus new high:
`Mujika & Padilla (2001)`, "Muscular characteristics of detraining in
humans", *Medicine & Science in Sports & Exercise*, and `Mujika & Padilla
(2000)`, "Detraining: loss of training-induced physiological and performance
adaptations. Part I" (*Sports Medicine*; abstract not retrieved, cited via
secondary sources), describe loss of adaptations with cessation, with
muscular characteristics typically staying above sedentary values in
detrained athletes; `35-return-from-layoff.md` carries `Burtscher et al.
(2022)`: masters VO2max decline tracks volume change, and oxidative capacity
loss is largely recoverable. So returning to a previous best is faster than
reaching a new high. **Test:** after a layoff, FTP recovery to 90% of the
prior best should be faster than the matching gain above that best.

### Engine constants: annual gain by training age (FTP, threshold power)

`Coach judgment:` fraction of current value; training age is derived from
the athlete's logged structured-training history in this sport.

| Training age | Realistic <= | Stretch <= | Basis |
|---|---|---|---|
| untrained (under 1 yr structured) | 0.15 | 0.30 | forum year-one 10-20%, aggressive upper |
| recreational (1-3 yr) | 0.08 | 0.15 | forum year-two 5-10% |
| trained (3+ yr) | 0.05 | 0.10 | short-block max 8-9% (Neal, Ronnestad) |
| elite (within ~15% of ceiling) | 0.015 | 0.03 | `Jones & Carter` plateau logic |

Swim CSS and run pace: no verified annual-rate source found. `Coach
judgment:` use the same fractions applied to speed (not time): a 5% speed
gain is about 4.8% less time.

## Band thresholds for the checker

`Coach judgment:` inputs are `baseline` (athlete's current-season best in the
metric; if current form is below season/lifetime best, use current for
runway and flag rebuild), `target`, `weeks` to the target date, training age
(table above), age and sex, and the ceiling table.

- `required_gain = target / baseline - 1`
- `allowance(r) = r x age_gain_factor x runway_factor`
  - `age_gain_factor`: 1.0 under 50; 0.9 for 50-59; 0.75 for 60+
  - `runway_factor = (weeks / 52)^0.8` (0 to 1 yr; the exponent over 1 gives
    diminishing returns for longer runways)
  - rebuild (target at or below the athlete's own previous best): multiply
    both allowances by 1.5 (Mujika & Padilla direction; the 1.5 is a guess)
- Bands:
  - beyond-ceiling: target at or faster than ceiling_adj (record time /
    `age_factor`, or W/kg x `age_factor`), unless the athlete's own history is
    within 3% of that ceiling; refused, never a plan
  - realistic: `required_gain` <= `allowance(realistic)`
  - stretch: <= `allowance(stretch)`
  - unlikely: above stretch and below ceiling; athlete must explicitly
    acknowledge (recorded like a `ConfirmationRecord`)
- No logged history in the sport: treat as untrained, widen the band, and
  never return "realistic" for a target within 15% of the (age-adjusted)
  record; the 15% margin is `Coach judgment:` for "elite target".

### Acceptance anchors (assumptions: male, about 45, trained cyclist, 1 year runway, 278 W season best)

| Case | required_gain | Allowance (1 yr, age 45) | Band |
|---|---|---|---|
| 278 W to 300 W | +7.9% | realistic 0.05, stretch 0.10 | stretch |
| 278 W to 360 W | +29.5% | stretch 0.10 | unlikely |
| 2:00 marathon, no running history | n/a | ceiling_adj = 1:59:30 / 0.93 = 2:08:25 | beyond-ceiling |

300 W at an assumed 80 kg is 3.75 W/kg, 360 W is 4.5 W/kg, both under the
age-scaled ceiling (6.5 x 0.93 = 6.0 W/kg), so 360 W is "unlikely", not
refused. The marathon target of 2:00:00 is within 0.5% of the unscaled record
(1:59:30; the task-spec figure of 2:00:35 is outdated, since Kiptum's 2023
mark was superseded in April 2026) and far faster than the age-adjusted
ceiling of 2:08:25, so it is refused; the no-history rule (within 15% of the
record) independently blocks "realistic".
**Test:** the three rows above run as engine unit tests; the marathon case
must stay beyond-ceiling when ceiling records are updated by a few seconds.
