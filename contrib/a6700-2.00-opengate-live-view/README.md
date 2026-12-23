# A6700 2.00: pink and black bands in live view after switching from stills to movie

Ref: [FireHydrant](https://github.com/Himpq/FireHydrant/blob/d58eef8e7be8703f27e82659f39d7ea235bbe290/opengate_glitch/README.md)

With open gate enabled in stills mode, switching back to movie standby produced a pink strip above a black band at the bottom of the LCD. The fault was reproducible at PAL 25p and 50p. Starting and stopping a recording or switching from the LCD to the viewfinder and back cleared the bands until the next switch from stills.

ZpdController restored the stock 16:9 line count after SplitEEController had configured the receiver for open gate. Updating seven 32-bit words in three ZPD records resolved the fault without changing the mode switch sequence.

## RAW buffer comparison

The display dimensions, scaling and crop matched before and after recovery. The sensor register values also matched apart from exposure and gain.

The comparison covered 16 rows at the same RAW buffer address (DMM unit `0x43E`), with 64 bytes sampled at each end of each row.

In the affected frame, the image ended at row 3348, the height of the stock 16:9 window. Some data remained around row 3400, but all samples from rows 3480 to 3880 were zero. After recovery, the buffer contained image data down to row 3880.

## Shared SensorIF registers

On firmware 2.00 the CP routine at `0x00267B10` writes 17 words to L0 SensorIF using the offset table at `0x00D34AC0`. The source depends on the wrapper type.

- Types 0 and 2 (SplitEEController) take the words at picture record + `0x274`.
- Type 3 (ZpdController) takes them at ZPD record + `0x88`.

At 25p, [the L5 sensor step](../../windows/tools/modding/designs/ogsq_a6700_v1.json) changes the word at `0x00D3885C + 0x2A0` from 3503 to 4043. The ZPD record retains 3503 at `0x00D4AB5C + 0xB4`. Both controllers write to SensorIF + `0x1434`. If ZPD writes last, the receiver cuts the frame short.

Across 18 observations before the fix, newly created controller pairs had consecutive handles and produced a normal image. When the camera reused the ZPD instance from stills mode, the handles differed by three and the bands appeared. Running ZPD again restored the same stock line count.

## ZPD record changes

The table lists CP virtual addresses for ILCE-6700 firmware 2.00. Each value represents one little-endian 32-bit word. They match the 5952 × 3876 window in L5 and the 5612 × 3732 PAL 50p window in [Q5](../../windows/tools/modding/designs/ogsq50_a6700_v1.json).

| Step | ZPD record + offset | CP address | SensorIF | Stock | Open gate |
|---|---|---|---|---|---|
| ogsq | `0x00D4AB5C + 0xA4` | `0x00D4AC00` | `+0x1424` | `0x00000056` | `0x00000062` |
| ogsq | `0x00D4AB5C + 0xB4` | `0x00D4AC10` | `+0x1434` | `0x00000DAF` | `0x00000FCB` |
| ogsq | `0x00D4AB5C + 0xC8` | `0x00D4AC24` | `+0x1454` | `0x00920012` | `0x009E0012` |
| ogsq | `0x00D4ADCC + 0xB4` | `0x00D4AE80` | `+0x1434` | `0x00000DE1` | `0x00000FF1` |
| ogsq50 | `0x00D4B03C + 0xA4` | `0x00D4B0E0` | `+0x1424` | `0x00000054` | `0x00000060` |
| ogsq50 | `0x00D4B03C + 0xB4` | `0x00D4B0F0` | `+0x1434` | `0x00000CED` | `0x00000F39` |
| ogsq50 | `0x00D4B03C + 0xC8` | `0x00D4B104` | `+0x1454` | `0x00900012` | `0x009C0012` |

The record at `0x00D4ADCC` uses the 136-row phase-detect layout. Only its total changes, from 3356 + 197 to 3884 + 197. The other two records also change the lead-in and auxiliary row range.

[T5](../../windows/tools/modding/designs/ogsq32_a6700_v1.json) reads a 5952 × 3968 window. Its first picture record has 4137 at + `0x2A0`, where L5 has 4043. The camera tests covered L5 and Q5 only.

## Camera test results

After the update, repeated switches between stills and movie standby in PAL 4K and 5.76K open gate produced no bands or flicker. The LCD also remained clear with handles `0x15` and `0x18`, confirming that the fix worked when the camera reused the ZPD instance.

## Implementation reference

VideoModes groups the [four L5 entries](https://github.com/Himpq/Pilot/blob/f2f72865be984966405a8b01bb5aa2058b0ddc5c/modules/video_modes/al6k_tables.h#L350-L357) and [three Q5 entries](https://github.com/Himpq/Pilot/blob/f2f72865be984966405a8b01bb5aa2058b0ddc5c/modules/video_modes/al6k_tables.h#L819-L824) in separate tables and [applies and restores them with their respective sensor steps](https://github.com/Himpq/Pilot/blob/f2f72865be984966405a8b01bb5aa2058b0ddc5c/modules/video_modes/pilot_video_modes.c#L1650-L1692).
