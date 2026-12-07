# Practical mastering workflow

## Input and decision record

Identify the approved input by path, SHA-256 and sample rate. Record media origins, source edits, key and tempo confidence, energy, phrase anchors, intended audio roles, protected sample ranges, audition system and deliverables. Note absent inputs. Never invent an isolated stem, key or artist approval. Keep matching decisions for arrangement separate from mastering decisions on an approved stereo mix.

Check section boundaries with overlap. An opening transient can drive true peak for the entire track. A softer answering vocal can be masked only when another hook coincides with it. A wide chorus can change noticeably in mono while overall correlation remains high. Each possibility earns an excerpt and documented observation.

## Measure and compare

```sh
python3 scripts/audio_qc.py inspect approved-mix.wav candidate.wav candidate.mp3
python3 scripts/audio_qc.py compare-pcm approved-mix.wav candidate.wav --start-sample 7200000
```

The second example compares the samples from 2:30 onward at 48 kHz. Use the actual protected boundary and matching lossless PCM files. If the supplied mix is lossy or must be resampled, establish a fixed decoded PCM reference on the intended output-rate clock before processing. The exit status reflects exact equality, not resemblance. Keep a separate lossy timing and audible tail check.

Use EBU R128 / BS.1770 on encoded files after decode. Retain loudness and true peak before and after each approved change. Compare integrated, short-term, loudness range and section peaks when they answer a defined question. Preserve native rates unless the brief calls for conversion. For timing and polarity use sample correlation at several events, accounting for codec delay. For tone, use windowed spectral power (Welch or STFT), channel views and matched playback. For vocal competition, measured source correlation is a clue and does not name the competing words.

Build an A/B by exporting the same musical interval from each version. Include lead-in and response. Measure each excerpt with `ffmpeg -af ebur128=peak=true -f null -`, use plain gain to match perceived level, and remeasure. A target such as −19 LUFS is convenient for comparison and is not a release target. Use short identical edge fades if needed for playback. Keep the two starts, original track time and the blind answer key. If comparing with a model, include a known alteration and a byte-identical repeat. A missed control limits model-led preference claims. Avoid putting match gain in the release render.

## Select and deliver

Keep a parameter sheet and versioned candidates. Match output levels when bypassing a processor. Check gain and limiting independently from a compressor trial. For local edits, verify unchanged PCM outside the interval if preservation was intended. If using FFmpeg's lookahead limiter, turn auto-level off, account for latency, and verify peak and sample alignment after resampling and encoding. Validate any limits against the actual delivery brief.

Deliver an archival WAV plus the required DJ/streaming derivative. If artist approval is pending, label the file a candidate. Record role, time range, decision, settings, input and output identities, comparison result, validation, remaining limits and the owner's choice. The learning entry should distinguish a technique worth reusing, a track-specific choice, and an experiment that did not earn adoption.

## Method sources

[ITU-R BS.1770 loudness and true peak](https://www.itu.int/rec/R-REC-BS.1770/) · [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html) · [SciPy signal processing](https://docs.scipy.org/doc/scipy/reference/signal.html) · [Ian Shepherd on workflow and level matching](https://productionadvice.co.uk/home-mastering-headstart-lesson-1/) · [Mastering EQ and audition examples](https://www.izotope.com/en/learn/how-to-eq-your-master)
