# aRRIe Mastering

An agent skill for preparing DJ edits, mashups and stereo mixes for delivery. It keeps the intended phrasing and ending in view while the artist compares the sound and the verifier checks the files.

**Version 0.1.0** is the first code baseline. It includes the mastering protocol and a local audio verification tool.

## Workflow

![Technical workflow map with four mastering layers, decisions, tools, evidence and approval](mashup/images/mastering-workflow.png)

The [editable architecture page](mashup/architecture.html) shows the decisions and tools at each layer. The listener sets the target and judges the level-matched comparison. The skill guides the work and records evidence. The bundled verifier measures files and checks protected PCM ranges.


## Project layout

- [`skills/`](skills/arrie-mastering-skill-v0/SKILL.md) holds the reusable skill, configuration, and audio verification code.
- [`mashup/`](mashup/README.md) holds the research, lessons, execution plan, and job record template.

## Use the skill

Read the [agent entry point](skills/arrie-mastering-skill-v0/SKILL.md) and the [operating reference](skills/arrie-mastering-skill-v0/references/method.md). The helper needs Python 3 with FFmpeg and ffprobe on your PATH. It reads audio locally and reports measurements as JSON.

```sh
python3 skills/arrie-mastering-skill-v0/scripts/audio_qc.py inspect master.wav dj-edit.mp3
```

Use `compare-pcm` to check a designated sample range between matching lossless PCM files. Record the output identity, the listening decision and one lesson in each job. Keep per-track processing values in that track’s job record.
