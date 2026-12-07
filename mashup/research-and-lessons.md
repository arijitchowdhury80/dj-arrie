# Mashup mastering research and lessons

## Source fit comes first

Check the exact recordings and mixes in use. Compare key and the notes that actually meet, tempo and downbeat alignment, energy, and song structure. Mark the vocal pickups, phrase handoffs, drops and ending that define the edit. Listen to the overlaps in context. A whole-file key or tempo tag can miss what happens in one phrase.

Source fit establishes the arrangement and what should be heard. The approved stereo mix is the sound the mastering workflow receives.

## What the evidence can tell you

| Evidence | Use it for | Listening check |
|---|---|---|
| Short-term and integrated loudness | Locate changes in section level and compare delivery versions. | Does the rise or drop support the arrangement? |
| Sample and true peak | Locate overs and estimate headroom, then recheck after encoding. | Does the loud transient still hit without audible distortion? |
| Waveform alignment and spectral balance | Identify which source is present and where energy builds up. | Can you follow the lead, kick or bass in the actual blend? |
| Mono fold and stereo comparison | Find changes in level and width in repeatable passages. | Do the essential vocal and hook hold up? |
| Sample-range identity | Confirm an intentional pause or tail survived in the lossless output. | Does the full export end as intended? |

[ITU loudness and true-peak standard](https://www.itu.int/rec/R-REC-BS.1770/) · [EBU loudness methods](https://tech.ebu.ch/loudness/) · [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html) · [SciPy signal processing](https://docs.scipy.org/doc/scipy/reference/signal.html)

## Lessons from the first mastering pass

- **Intentional silence belongs on the brief.** A meter can detect a quiet hold after the last phrase. Confirm its purpose before proposing an edit. Protect the chosen range and compare its samples on delivery.
- **Treat a competing vocal as a listening question.** A source-assisted chant dip can be measurable and still lose a level-matched audition. Keep the artist’s preferred balance. Use the original stem or track when you need precise control of one part.
- **Compare at equal playback level.** Keep a gain-only or bypass reference so extra loudness cannot decide the result on its own. Compare one intervention at a time. Blind duplicate and known-alteration controls help reveal unreliable preferences.
- **Use the minimum processing that earns its place.** Gain and peak control can meet a demonstrated delivery need. Add EQ or compression when a specific problem or audible goal warrants it, then check impact on the surrounding phrases.
- **Verify the exact delivered format.** A clean WAV peak does not predict every lossy encode. Decode the MP3 separately, check the full runtime and listen through the ending. Record the approved file identity.

[Abbey Road mix preparation guidance](https://www.abbeyroad.com/news/online-mastering-abbey-roads-tips-for-preparing-a-mix-for-mastering-2559) · [Ian Shepherd on mastering and level matching](https://productionadvice.co.uk/home-mastering-headstart-lesson-1/) · [Mastering EQ by Jett Galindo](https://www.izotope.com/en/learn/how-to-eq-your-master)

## Tool roles

Use FFmpeg and ffprobe for full decode, format, codecs, time ranges and loudness. Use Python with NumPy and SciPy where waveform, frequency or stereo analysis needs finer detail. Use the production session or known stems for layer-specific edits, and a consistent monitoring setup for level-matched listening. Record tool versions and sample boundaries in the job record.
