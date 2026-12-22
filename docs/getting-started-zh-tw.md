---
title: 繁體中文入門
description: 安裝 Rigora，並用內附角色 Imeru 播放第一段動作。
permalink: /getting-started-zh-tw/
lang: zh-Hant
---

[English](getting-started.md)

<div class="film">
  <video controls muted playsinline preload="none" width="1280" height="720" poster="{{ '/assets/intro-poster-zh-tw.png' | relative_url }}" aria-label="介紹影片：Imeru 揮手、拆成 36 個部件，並在 Rigora 中編輯、擺姿勢與播放動作">
    <source src="{{ '/assets/intro-zh-tw.mp4' | relative_url }}" type="video/mp4">
    <a href="{{ '/assets/intro-zh-tw.mp4' | relative_url }}">觀看介紹影片</a>
  </video>
  <p>37 秒，沒有聲音。</p>
</div>

![Rigora 編輯器：中央是畫布上正在揮手的 Imeru，右側是參數，下方是動作清單](assets/editor-zh-tw.png)

## 選擇安裝方式

| | Windows 下載版 | 從原始碼安裝 |
| --- | --- | --- |
| 需要 | 64 位元 Windows 10（1809 以上）或 11 | Git 與 Python 3.11 以上版本 |
| 版本 | 0.1.1 | 目前的 `main` 分支，包含本手冊的所有功能 |
| 適合 | 先看看效果 | 長期使用、即時追蹤、macOS 與 Linux |

下載版比 `main` 舊，沒有[更新紀錄](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/CHANGELOG.md)中
*Unreleased* 列出的功能，例如綁定診斷、合成、匯出動畫、輸入裝置校正與多角色桌寵。
下載與校驗步驟請見 [Windows 使用說明](windows.md#traditional-chinese)，完成後從[播放第一段動作](#play)繼續。

## 從原始碼安裝
{: #source-install }

編輯器需要可使用 OpenGL 的桌面環境。在 Windows PowerShell 執行：

```powershell
git clone https://github.com/Jeffrey-Tool-Projects/Rigora.git
cd Rigora
python -m venv .venv
.venv\Scripts\python.exe -m pip install ".[gui]"
.venv\Scripts\python.exe -m rigora
```

macOS 或 Linux 請以 `python3 -m venv .venv` 建立環境，並把最後兩行的
`.venv\Scripts\python.exe` 改成 `.venv/bin/python`。

直接用路徑呼叫環境裡的 Python，就不必啟用虛擬環境，也不會裝到別的 Python。
之後要更新時，執行 `git pull` 再重跑一次安裝指令。

## 切換成繁體中文

第一次啟動時介面是英文。選擇 **Rigora > Language > Traditional Chinese**，再重新啟動程式。
以下使用繁體中文介面的名稱。

## 播放第一段動作
{: #play }

1. 選擇 **檔案 > 範例 > Imeru**。
2. 在下方 **動作** 面板點一下 `wave`，角色會立刻揮手。
3. 拖曳右側 **參數** 面板的滑桿，自己擺姿勢。
4. 按 **重置為靜止狀態** 回到原本的姿勢。
5. 想保留修改時，先用 **檔案 > 另存為…** 存成自己的檔案再編輯。

啟動時也可以直接指定角色檔：

```powershell
.venv\Scripts\python.exe -m rigora path/to/model.puppet
```

## 加入攝影機、麥克風等功能

攝影機追蹤、麥克風對嘴、虛擬攝影機與 NDI 需要額外的套件。在編輯器打開功能時，如果缺少套件，
Rigora 會詢問是否安裝；**檔案 > 安裝相依套件…** 可以一次裝齊這四項。
想自行安裝，或要使用桌寵的全域熱鍵時，在安裝指令中加上套件名稱：

```powershell
.venv\Scripts\python.exe -m pip install ".[gui,webcam,lipsync]"
```

所有選用套件列在[功能參考](reference.md#optional-features)（英文）。
第一次使用攝影機追蹤時，還會下載約 4 MB 的臉部模型。

## 遇到問題時

| 問題 | 處理方式 |
| --- | --- |
| 找不到 `rigora` 模組 | 在專案資料夾重新執行安裝指令，並用同一個 Python 啟動。 |
| 缺少 `PySide6` 或 `OpenGL` | 在該環境安裝 `".[gui]"`。 |
| 視窗打不開，或出現 OpenGL 錯誤 | 更新顯示卡驅動程式，並確認是在桌面環境中執行。 |
| 攝影機或麥克風沒有反應 | 先在系統的隱私權設定允許存取，再看[疑難排解](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/puppet_guide.zh-TW.md#疑難排解)。 |

## 接下來

[繁體中文 Puppet 指南](https://github.com/Jeffrey-Tool-Projects/Rigora/blob/main/puppet_guide.zh-TW.md)
逐步說明直播、製作動畫、匯入素材、綁定與桌面角色。
