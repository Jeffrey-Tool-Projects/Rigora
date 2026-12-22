---
title: Windows download
description: Run Rigora on Windows without installing Python.
permalink: /windows/
---

[Download the latest release](https://github.com/Jeffrey-Tool-Projects/Rigora/releases/latest)
· [繁體中文說明](#traditional-chinese)

The download is a portable folder with Python and the editor inside. It is not an
installer, and it changes nothing outside its folder and your settings folder.

> Version 0.1.1 is older than this handbook. It has none of the features listed
> under *Unreleased* in the
> [changelog](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/CHANGELOG.md).
> To use those, [install from source](getting-started.md#install-from-source).

## Install

You need 64-bit Windows 10 (version 1809 or later) or Windows 11, and a graphics
driver with OpenGL.

1. Open the [latest release](https://github.com/Jeffrey-Tool-Projects/Rigora/releases/latest)
   and download `Rigora-windows-x64.zip` and `SHA256SUMS.txt` from **Assets**.
2. [Check the ZIP](#check-the-download).
3. Right-click the ZIP, choose **Extract All**, and pick a folder you can write to.
4. Open the extracted `Rigora` folder and run `Rigora.exe`.

Keep everything in that folder together: `Rigora.exe` does not work on its own or
from inside the ZIP. To try it, follow [Play a motion](getting-started.md#play-a-motion).

You can also pass a character on the command line:

```powershell
& "C:\Apps\Rigora\Rigora.exe" "C:\Characters\my-model.puppet"
```

## Check the download

In the folder with the two downloaded files, run:

```powershell
Get-FileHash .\Rigora-windows-x64.zip -Algorithm SHA256
Get-Content .\SHA256SUMS.txt
```

The two hashes must match. This shows the file arrived complete and unchanged from
the release; it is not a signature.

`Rigora.exe` is not code-signed, so Windows SmartScreen may warn you the first
time. Check that you downloaded it from the official repository and that the hash
matches before you decide to run it. Do not turn off your antivirus for it.

## What is included

The download has the editor, Imeru, and image, animation and video output. Webcam
tracking, microphone lip-sync, virtual camera, NDI and global hotkeys need
packages that are not in it.

When you turn on tracking, lip-sync, virtual camera or NDI in the editor, Rigora offers
to install its packages. It uses a 64-bit Python 3.12 it finds on the computer, or
downloads a private copy, and puts everything in your settings folder. If that does not
work for a feature, or you want global hotkeys,
[install from source](getting-started.md#add-an-optional-input) instead: that is the
setup these features are developed on.

## Settings and updates

Settings, downloaded models and recovery copies are in `%LOCALAPPDATA%\Rigora`.
Your characters stay wherever you save them.

To update, close Rigora, extract the new release into a new folder and run it from
there. Your settings carry over. Delete the old folder once the new version works.

## If it does not start

| Problem | What to do |
| --- | --- |
| A DLL or file is missing | Extract the whole ZIP again and keep the folder together. |
| Blank canvas or a graphics error | Update the graphics driver. Remote desktop sessions may not offer OpenGL. |
| The release has no `Rigora-windows-x64.zip` | Choose a release that has it. GitHub's *Source code* ZIP is not the application. |
| It closes at once | Look in `%LOCALAPPDATA%\Rigora\startup.log`. |

If the problem stays, [open an issue](https://github.com/Jeffrey-Tool-Projects/Rigora/issues)
with the Rigora version, the Windows version and the text from `startup.log`.

## 繁體中文說明
{: #traditional-chinese }

下載版是可攜式資料夾，內含 Python 與編輯器，不需要安裝。

> 0.1.1 版比本手冊舊，沒有[更新紀錄](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/CHANGELOG.md)中
> *Unreleased* 列出的功能。需要這些功能時，請[從原始碼安裝](getting-started-zh-tw.md#source-install)。

**安裝**

需要 64 位元 Windows 10（1809 以上）或 Windows 11，以及支援 OpenGL 的顯示卡驅動程式。

1. 開啟[最新版本](https://github.com/Jeffrey-Tool-Projects/Rigora/releases/latest)，從 **Assets** 下載
   `Rigora-windows-x64.zip` 與 `SHA256SUMS.txt`。
2. 用上方[校驗指令](#check-the-download)計算 ZIP 的 SHA-256，確認與 `SHA256SUMS.txt` 相同。
3. 對 ZIP 按右鍵選擇「解壓縮全部」，解壓到可寫入的資料夾。
4. 開啟解壓後的 `Rigora` 資料夾，執行 `Rigora.exe`。

請保留整個資料夾，不要只移動 `Rigora.exe`，也不要在 ZIP 裡直接執行。
介面語言可在 **Rigora > Language** 切換。

**安全提醒**

程式沒有數位簽章，第一次執行時 Windows SmartScreen 可能會警告。請先確認檔案來自官方儲存庫且校驗碼相符，
再決定是否執行；不要為此關閉防毒軟體。

**選用功能**

攝影機追蹤、麥克風對嘴、虛擬攝影機、NDI 與全域熱鍵需要額外的套件。在編輯器打開前四項時，Rigora 會詢問是否安裝：
它會使用電腦上的 64 位元 Python 3.12，找不到時下載一份專用的 Python，並把套件放進設定資料夾。
如果某項功能這樣裝不起來，或需要全域熱鍵，請改用原始碼安裝。

**設定與更新**

設定、下載的模型與復原副本位於 `%LOCALAPPDATA%\Rigora`，角色檔則留在你儲存的位置。
更新時先關閉程式，把新版解壓到新資料夾後執行，設定會沿用。

**無法啟動時**

請先更新顯示卡驅動程式，並確認已完整解壓縮。仍無法啟動時，查看
`%LOCALAPPDATA%\Rigora\startup.log`，並在[回報問題](https://github.com/Jeffrey-Tool-Projects/Rigora/issues)時附上內容。
