# CopyCut

Pick a Reel you like, add your own videos and photos, and get the same style of edit with your
footage. No editing skills needed.

> **Status:** in development. The source code is private; this page describes the project.

## The problem

Most people can make a basic cut. The cinematic Reels they admire need layered layouts, timing to
the music and careful shot selection, which takes real editing skill.

## What it does

1. Turns a reference Reel into a reusable template.
2. Picks suitable moments from your own footage.
3. Renders the finished video.
4. Lets you make light changes, or export the timeline to a professional editor.

```mermaid
flowchart LR
    R[Reference Reel] --> T[Template]
    F[Your footage] --> M[Matching]
    T --> M
    M --> P[Project file]
    P --> V[Finished video]
    P --> E[Editor export]
    P <--> A[Light editing]
```

## Design decisions

- **One source of truth.** Every edit is a validated JSON project; the renderer and exporters only
  read it.
- **Continuous shots.** A shot always comes from one stretch of one clip, never from stitched frames.
- **No forced matches.** If your footage lacks a shot, the aim is to say what is missing.
- **Privacy first.** Media is meant to stay on the phone, and is never used for training.
- **Open-source models only.** No paid or hosted AI services.

## Built with

Python, FastAPI, TypeScript, Remotion, FFmpeg, OpenTimelineIO, Kotlin and Jetpack Compose.
