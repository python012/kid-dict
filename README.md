# 📖 小小词典 · 本地版

一个跑在浏览器上的英汉词典，无广告，可定制，数据来自开源项目 [ECDICT](https://github.com/skywind3000/ECDICT)（77 万词条，MIT 许可）。

<img src="shots/home.png" width="760" alt="小小词典首页：随便点一个词就能查">

## 特性

- **1～2 毫秒**出结果，全部本地离线，不联网、无广告、不收集任何数据
- 边打边出候选词；拼错会纠错（`recieve` → 你是不是想找 `receive`）
- 中文反查：输入「家」回车，列出 home / family / furniture…
- 词条页：音标、大号中文释义、英文原文、考试标签、柯林斯星级、词形变化（点击可跳转）
- `A+ / A−` 调字号（会记住）、🌙 夜间模式、点左上角标题回首页、⭐ 收藏与历史存在浏览器本地
- 本地神经发音：[Kokoro-82M](https://github.com/hexgrad/kokoro)（Apache-2.0、纯离线），词条页点「美式发音」即听

## 快速开始

> **平台：目前只在 macOS 上验证过。** 词典服务本身是纯 Python 标准库（3.7+），换系统也能跑；
> 但「点收藏夹自动启动」用的是 macOS 的 launchd，双击 `.command` 脚本也是 macOS 专属。
> 其他系统怎么办见 [详细说明.md](详细说明.md#平台支持)。

```bash
# 1. 拿到词典数据（63MB，仓库里不包含）
mkdir -p data
curl -L -o data/ecdict.csv \
  https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv

# 2. 启动（首次会自动建库，约 6 秒）
./run.sh
```

打开 <http://127.0.0.1:8765/> 就能查词。

更省事的方式是双击 **`安装自动启动.command`**，把这个地址存进浏览器收藏夹——
以后点收藏夹就行，没运行时自动拉起，空闲 10 分钟自己退出。

想要好听的发音，再双击 **`安装发音包.command`**（约 340MB，装完点「美式发音」就是地道美式发音）。

## 更多

参数、局域网访问、发音音色、重建数据库、目录结构、排错 → **[详细说明.md](详细说明.md)**

## 许可与致谢

代码以 **MIT** 开源，见 [LICENSE](LICENSE)。

- 词典数据：[ECDICT](https://github.com/skywind3000/ECDICT)（MIT）——数据文件不入库
- 发音模型：[Kokoro-82M](https://github.com/hexgrad/kokoro)（Apache-2.0）——模型权重不入库

**设计协作**：**reedx** × **DeepSeek V4.1 Flash 1017**

架构、交互、视觉与实现由作者与 DeepSeek V4.1 Flash 1017 协调设计，所有取舍由作者拍板。