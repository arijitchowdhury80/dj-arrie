# aRRIe Mastering

An agent skill for preparing DJ edits, mashups and stereo mixes for delivery. It keeps the intended phrasing and ending in view while the artist compares the sound and the verifier checks the files.

**Version 0.1.0** is the first code baseline. It includes the mastering protocol and a local audio verification tool.

## Workflow

![Watercolor sketch of the mastering workflow from approved mix through listening, comparison, export verification and artist approval](mashup/images/mastering-workflow.jpg)

The sketch shows the sequence. The editable diagram below identifies the handoffs between the listener, the skill and the verification tool.

<details>
<summary>Editable workflow diagram</summary>

```mermaid
flowchart TD
    A["Approved stereo mix, source context, protected timing"] --> B["1. Listener sets the target"]
    B --> C["2. Skill guides diagnosis by section"]
    C --> D["3. Listener compares a targeted change at matched level"]
    D --> E["4. audio_qc.py inspects the written file and compares protected PCM"]
    E --> F["Listener approves exact export; job record retains evidence"]
    E -->|"Technical check needs work"| C
```

</details>

The workflow uses key, tempo, energy and arrangement to understand the mix. It starts with a full listen. Check the parts of the track that matter, compare a targeted change at the same playback level, and verify the actual written output. The artist decides which version to approve.

## Project layout

- [`skills/`](skills/arrie-mastering-skill-v0/SKILL.md) holds the reusable skill, configuration, and audio verification code.
- [`mashup/`](mashup/README.md) holds the research, lessons, execution plan, and job record template.

## Use the skill

Read the [agent entry point](skills/arrie-mastering-skill-v0/SKILL.md) and the [operating reference](skills/arrie-mastering-skill-v0/references/method.md). The helper needs Python 3 with FFmpeg and ffprobe on your PATH. It reads audio locally and reports measurements as JSON.

```sh
python3 skills/arrie-mastering-skill-v0/scripts/audio_qc.py inspect master.wav dj-edit.mp3
```

Use `compare-pcm` to check a designated sample range between matching lossless PCM files. Record the output identity, the listening decision and one lesson in each job. Keep per-track processing values in that track’s job record.
