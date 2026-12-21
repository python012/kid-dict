# 📖 小小词典 · 本地版

[English](README_EN.md) | **简体中文**

一个跑在浏览器上的极简英汉词典，无广告、纯离线、毫秒响应。数据来自开源项目 [ECDICT](https://github.com/skywind3000/ECDICT)（77 万词条，MIT 许可）。

<p align="center">
  <img src="shots/word.png" width="760" alt="小小词典界面预览">
</p>

## 特性

- **1～2 毫秒**出结果：纯 Python 标准库后端，零第三方依赖，全部本地离线，无广告、不联网、不收集任何隐私
- **权威英 / 美双音标**：全量修复上游 10 万+ 历史遗留脏字符与乱码，采用对标牛津 / 剑桥的现代标准国际音标（IPA），清晰分列
- **纯离线神经网络语音合成发音**：集成 [Kokoro-82M](https://github.com/hexgrad/kokoro)（Apache-2.0，CPU 本地推理），一键试听纯正地道的美式发音（`af_heart`）与英式发音（`bf_emma`）
- **边打边搜与容错**：输入时毫秒级联想补全；智能拼写纠错（`recieve` → 你是不是想找 `receive`）
- **中文反查**：输入「家」回车，按义项重新打分精选列出 home / family / furniture…
- **词条全景展现**：音标、大号中文释义、词性标签、英文释义、考试大纲标签（中高考/四六级/考研/雅思等）、柯林斯星级、词形变化还原（点击虚线词跳转），并提供一键跳转剑桥词典查证的快捷链接
- **查词历史与收藏**：右上角抽屉弹窗随时查看完整历史记录，支持底部翻页、鼠标悬浮单项删除、一键清空确认；⭐ 收藏和历史均保存在浏览器本地
- **学习体验调优**：`A+ / A−` 调字号并持久记忆、🌙 夜间/白天深浅模式随心切换

## 快速开始

支持 **macOS / Linux / Windows / Docker**，词典核心服务纯 Python 标准库（3.7+），无需任何数据库服务。

### 方式 1：Homebrew 一键安装（macOS 推荐 🌟）

安装包内已预置全量清洗索引完毕的完整数据库：

```bash
brew install python012/tap/kid-dict
kid-dict
```

### 方式 2：Docker 一键运行（跨平台 / NAS 推荐 🐳）

镜像已预置完整词典数据库与本地神经发音，无需本地 Python 环境：

```bash
docker run -d --name kid-dict \
  -p 8765:8765 \
  -v kid-dict-tts-cache:/app/data/tts-cache \
  --restart unless-stopped \
  ghcr.io/python012/kid-dict:latest
```

或使用仓库内的 Compose 文件：`docker compose up -d`。

打开 <http://127.0.0.1:8765/>（NAS 部署则用 `http://<NAS-IP>:8765/`）即可查词。

### 方式 3：从源码运行

```bash
# 1. 下载词典数据（约 63MB，仓库里不包含）
mkdir -p data
curl -L -o data/ecdict.csv \
  https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv

# 2. 启动服务（首次会自动建库并清洗音标，约 6 秒）
./run.sh
```

- **Linux**：直接运行 `./run.sh`；也提供 systemd socket 按需唤醒模版（`packaging/linux/`）。
- **Windows**：双击 **`启动小小词典.bat`**，离线神经发音请再双击 **`安装发音包.bat`**。
- **macOS**：双击 **`安装自动启动.command`** 配置 launchd 按需唤醒；需要神经发音再双击 **`安装发音包.command`**。

打开浏览器访问 <http://127.0.0.1:8765/> 即可查词。

### 离线神经网络语音合成发音：

macOS 双击 `安装发音包.command`（Windows 双击 `安装发音包.bat`），或直接使用 Docker 镜像——已内置 [Kokoro-82M](https://github.com/hexgrad/kokoro) 英美双音色纯离线模型，点击「英式发音」或「美式发音」即享地道真人级朗读。

## 更多

参数设置、局域网共享给 iPad/手机、发音音色切换、重建数据库、排错指南 → **[详细说明.md](详细说明.md)**

## 许可与致谢

代码以 **MIT** 许可开源，见 [LICENSE](LICENSE)。

- 词典数据：[ECDICT](https://github.com/skywind3000/ECDICT)（MIT）——数据文件不入库
- 发音模型：[Kokoro-82M](https://github.com/hexgrad/kokoro)（Apache-2.0）——模型权重不入库
