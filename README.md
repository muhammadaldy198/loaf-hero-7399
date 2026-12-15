[![make.fun](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7) [![rank](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/muhammadaldy198/loaf-hero-7399/rank.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/leaderboard) [![reward](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/muhammadaldy198/loaf-hero-7399/reward.svg)](https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7)

# Loaf Achieved

Entry for the make.fun bounty https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7

A tiny teal kitchen robot in a flour-smudged white apron hoists a huge, round,
spiral-scored sourdough boule over its head. The board tilts, the dough slumps
off its right end like a melting hat brim, and flour pours from the drooping
tip. The robot leans back on bent knees, grinning: one eye squeezed into a proud
crescent, the other wide and glowing.

## Design / mechanism

- **Pure stdlib.** `main.py` uses only `math`, `array`, `zlib`, `struct`, `os`.
  It has its own rasteriser and PNG encoder (Sub filter + zlib level 9).
- **Analytic shapes.** Rounded-box SDFs (head, visor, body, board, feet),
  capsules (limbs, utensils), ellipsoids (joints, mitts) and a smooth-union
  height field for the loaf. That field uses log-sum-exp over five ellipsoid
  lobes: dome, lopsided hump, slump, brim and drip.
- **Shading.** Normals come from the fields. A warm wrap-diffuse window key
  comes from the upper left, with a cool sky fill, a cool rim, Blinn specular
  (glossy visor, satin crust), AO where the loaf sits on the board and under
  the board on the head, and warm edge glow on the crust.
- **Loaf.** A perspective Archimedean spiral score with an open pale groove,
  a shadowed lip and a lit ear. The crust colour varies with noise, flour dust
  collects on upward faces, and stretch cracks show on the sagging brim.
- **Story beats.** Bent squashed antenna under the board, paw-print flour
  smudge on the visor cheek, two mitt prints and a dusted hem on the apron,
  a flour cloud at the feet, a flour stream from the drip, falling flour snow,
  a sweat drop, wobble ticks, and steam curls.
- **Kitchen.** A warm wall with a glowing window and light rays, faint tiles,
  a hazed utensil rail, a butcher-block counter, soft wall shadows and a vignette.
- Anti-aliasing comes from the distance fields. A hand-rolled LCG makes the
  output deterministic, and the output is byte-identical between runs.

## Rubric checklist

- [x] On subject: flour-dusted robot, apron, one squinting glowing eye, both arms hoisting a lopsided sourdough
- [x] Character charm: open smile, blush, proud squint plus hopeful wide eye, straining bow-legged stance
- [x] Comedic timing: loaf slumping off the tilted board, flour pouring and bursting, proud face
- [x] Clarity at 320 px: big round loaf top, small teal robot below, dark visor face as the focal point
- [x] Warm film craft: amber/cream palette against teal, window key, rim light, AO, haze, vignette

## Composition notes and known limits

- I tuned the image to read at 320 px. The round loaf is the top mass, the dark
  visor is the focal point just below it, and the sagging tip and its flour
  stream sit on the right as the punchline.
- The spiral score is mathematically regular, so the crust colour noise and the
  groove jitter have to carry the hand-made feel.
- The lighting has no true cast shadows. Contact darkening is faked with AO
  terms and soft multiplicative blobs.

## Usage

```sh
python3 main.py                          # writes /output/entry.png
MAKEFUN_OUTPUT_DIR=out python3 main.py   # writes out/entry.png
```

Output is a 1024x1024 RGB PNG of about 0.49 MB. It renders in about 8-11 s
on one core.

## Tests

```sh
python3 -m unittest -v test_entry.py
```

The tests check the PNG signature, that IHDR is 1024x1024 8-bit RGB, that the
file is at most 1 MiB, that two runs give identical bytes, and that the image
has real colour variance.
