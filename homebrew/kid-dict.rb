class KidDict < Formula
  desc "极简英汉词典 · 本地离线、毫秒响应、英美双发音"
  homepage "https://github.com/python012/kid-dict"
  url "https://github.com/python012/kid-dict/releases/download/v1.0.0/kid-dict-v1.0.0.tar.gz"
  # 发布后，GitHub Actions 会自动算出这个 sha256，替换下面这行即可
  sha256 "PUT_ACTUAL_SHA256_HERE"
  license "MIT"

  depends_on "python@3.12"

  def install
    # 把项目核心文件与预建数据库安装到独立的 libexec 目录
    libexec.install Dir["*"]

    # 在 bin 目录下生成可执行脚本 `kid-dict`
    (bin/"kid-dict").write_env_script(
      Formula["python@3.12"].opt_bin/"python3",
      "#{libexec}/app.py",
      PATH: "#{Formula["python@3.12"].opt_bin}:$PATH"
    )
  end

  service do
    run [opt_bin/"kid-dict", "--no-browser"]
    keep_alive false
    working_dir var/"kid-dict"
    log_path var/"log/kid-dict.log"
    error_log_path var/"log/kid-dict.error.log"
  end

  def caveats
    <<~EOS
      📖 小小词典 · 安装成功！

      1. 命令行启动并打开浏览器：
         kid-dict

      2. 作为后台系统服务管理：
         brew services start kid-dict

      3. 浏览器查词地址：
         http://127.0.0.1:8765/
    EOS
  end

  test do
    system "#{bin}/kid-dict", "--help"
  end
end
