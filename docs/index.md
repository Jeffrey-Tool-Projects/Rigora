---
title: Overview
description: Rig a 2D character, animate it, perform with it live, or keep it on your desktop.
permalink: /
home: true
---

<section class="hero">
  <div>
    <p class="eyebrow">The Rigora handbook</p>
    <h1>Bring your<br>characters to life.</h1>
    <p class="lead">Rig a 2D character, animate it, perform with it live, or keep it on your desktop. One <code>.puppet</code> file holds the character and everything it can do.</p>
    <div class="actions"><a class="button" href="{{ '/getting-started/' | relative_url }}">Start with Imeru</a><a class="button secondary" href="{{ '/getting-started-zh-tw/' | relative_url }}">繁體中文入門</a></div>
  </div>
  <div class="hero-art"><img src="{{ '/assets/imeru.png' | relative_url }}" alt="Imeru, the bundled character with teal hair and an ivory and teal jacket" width="512" height="832"></div>
</section>

## See what it does

<div class="film">
  <video controls muted playsinline preload="none" width="1280" height="720" poster="{{ '/assets/intro-poster.png' | relative_url }}" aria-label="Introduction film: Imeru waves, comes apart into her 36 parts, and is edited, posed and animated in Rigora">
    <source src="{{ '/assets/intro.mp4' | relative_url }}" type="video/mp4">
    <a href="{{ '/assets/intro.mp4' | relative_url }}">Watch the introduction film</a>
  </video>
  <p>37 seconds, no sound. Also in <a href="{{ '/assets/intro-zh-tw.mp4' | relative_url }}" lang="zh-Hant">繁體中文</a> and <a href="{{ '/assets/intro-zh-cn.mp4' | relative_url }}" lang="zh-Hans">简体中文</a>.</p>
</div>

## Choose where to begin

<div class="cards">
  <a class="card" href="{{ '/getting-started/' | relative_url }}"><span class="card-number">NEW HERE</span><h2>Getting started</h2><p>Install Rigora and play your first motion.</p></a>
  <a class="card" href="{{ '/user-guide/' | relative_url }}"><span class="card-number">MAKING SOMETHING</span><h2>User guide</h2><p>Import art, rig it, animate, stream and export.</p></a>
  <a class="card" href="{{ '/desktop-companions/' | relative_url }}"><span class="card-number">ON THE DESKTOP</span><h2>Desktop companions</h2><p>Run characters on your desktop and script what they do.</p></a>
  <a class="card" href="{{ '/reference/' | relative_url }}"><span class="card-number">SCRIPTING</span><h2>Commands and files</h2><p>The command line, MCP tools, file format and settings.</p></a>
</div>

## The editor

![The editor with Imeru waving: the canvas in the middle, parameters on the right, motions below](assets/editor.png)

The canvas shows the character. The **Parameters** dock poses it, the **Motions**
dock plays its animations, and the **Expressions**, **Pose** and **Bones** docks
sit beside the parameters. Everything else is in the menus above the toolbar. The
**Desktop Pet** tab controls characters on your desktop.

## Which version this describes

The handbook follows the `main` branch. The Windows download, **0.1.1**, is
older: it has none of the features listed under *Unreleased* in the
[changelog](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/CHANGELOG.md),
including the rig doctor, compositions, the export queue, input calibration, the
**Characters** tab and most commands.
[Install from source](getting-started.md#install-from-source) to use them.

Rigora is open source under the
[MIT License](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/LICENSE).
