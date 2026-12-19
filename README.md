# ctfile-dl

城通网盘（ctfile）分享链接的下载器，提供命令行与图形界面两种使用方式，支持访问密码分享、分块并发、断点续传与批量下载。

本项目为个人自用工具整理开源，与城通网盘及其运营方无任何关联，未获得其授权或认可。许可证为 GPL-3.0-or-later。

---

## 免责声明

在使用本软件前，请完整阅读本节。下载、复制、运行或以任何方式使用本软件，即视为你已阅读、理解并同意以下全部条款。

1. **用途限定**：本软件仅用于下载你本人有权访问、且有权保存和使用的文件。你应当自行确认对目标文件拥有合法的访问权与使用权，包括但不限于文件所有权、分享者授权以及所在地法律法规的要求。
2. **遵守服务条款**：使用者应自行遵守城通网盘的用户协议、robots 规则及其他适用约定。本软件不提供、也不应被用于绕过付费会员、增值服务、广告展示、下载配额、人机验证等任何访问控制机制；本项目不含破解功能，涉及密码的分享仍需使用者自行通过官方页面完成验证。
3. **禁止用途**：不得将本软件用于批量抓取、恶意爬取、拒绝服务、侵犯他人著作权或商业秘密、传播违法或侵权内容、规避技术保护措施，以及其他违反法律法规或公序良俗的行为。
4. **风险自负**：本软件按“现状”提供，不附带任何明示或默示的担保，包括但不限于适销性、特定用途适用性和不侵权的担保。使用者应自行承担使用本软件可能导致的全部风险与后果，包括数据损坏、下载失败、账号受限、网络流量费用及任何直接或间接损失。
5. **责任限制**：在适用法律允许的最大范围内，作者与贡献者不对因使用或无法使用本软件而产生的任何直接、间接、偶然、特殊或后果性损害承担责任，无论其基于合同、侵权或其他理由，即使已被告知此类损害的可能性。
6. **合规责任**：使用者应自行确保其行为符合所在地法律法规。因使用本软件引发的任何争议、投诉、索赔或法律责任，均由使用者自行承担，与作者及贡献者无关。
7. **第三方内容**：本软件不托管、不存储、不分发任何文件内容，仅依据使用者提供的链接与其访问凭据发起请求。文件内容的合法性、真实性与完整性由分享者及使用者负责。
8. **权利主张**：若权利人认为本项目存在侵权内容，可通过仓库 Issue 联系，作者将在核实后及时处理。

如果你不同意上述任何条款，请立即停止使用并删除本软件。

---

## 功能

- 解析 `https://<域名>/f/<uid>-<file_id>-<fk>` 形式的单文件分享链接
- 支持设置了访问密码的分享；解锁后的 `access_pass` 票据可本地缓存复用（默认 20 小时）
- 分块并发下载，默认 2 连接、4 MB 分块，可调
- 断点续传：进程退出、断网或按 Ctrl+C 后，重跑同一命令即从断点继续
- 直链过期自动刷新；服务端返回 503 时指数退避重试；单个分块失败达上限后跳过并继续其他分块，连续失败过多则整体中止并给出原因
- 识别“HTTP 200 但内容是限流错误页”的响应，按限流处理并自动更换直链
- 批量下载：命令行传多个链接，或使用清单文件
- 可选限速、HTTP 代理、自定义 User-Agent、跳过证书校验
- 下载后校验：文件大小，或调用 `unzip -t` 校验 ZIP 完整性
- 支持 `--json` 结构化输出，便于脚本调用；支持 `--probe` 仅解析不下载
- 磁盘空间预检查；中断与失败时保留状态文件，便于续传
- 仅依赖 Python 3.8+ 标准库，无第三方依赖，也不需要外部下载工具
- 附带 tkinter 图形界面，支持同一批链接共用密码、进度与速度显示、一键停止与续传

## 平台支持

| 平台 | 支持情况 | 说明 |
| --- | --- | --- |
| Linux x86_64 / i686 | 支持 | Python 3.8+，源码运行或用 `build_exe.sh` 打包；打包产物与构建机的 glibc 版本绑定，建议在目标发行版上构建 |
| Windows 10 / 11 x64 | 支持 | Python 3.8+，用 `build_exe.bat` 打包成 exe |
| Windows 7 SP1 x86 / x64 | 支持 | 需 32 位 Python 3.8.10（最后一个支持 Win7 的版本）+ PyInstaller 5.13.2，用 `build_exe_win7.bat` 打包；详见下节 |
| macOS | 可用未测试 | Python 3.8+，`build_exe.sh` 可打包，未做持续测试 |

图形界面在下列平台的可用范围与命令行一致；Linux 侧需要系统 tk 运行库，详见“图形界面”一节。

Windows 7 注意事项：

- 必须使用 32 位 Python 3.8.10，3.9 起不再支持 Windows 7；`build_exe_win7.bat` 会先检查版本与位数
- PyInstaller 6.x 不再保证 Win7 可用，脚本固定安装 5.13.2
- 系统需安装 SP1 及 TLS 1.2 相关更新（KB3140245），否则访问 HTTPS 接口会失败
- 程序启动时会把控制台代码页切到 65001 并按 UTF-8 输出，中文不会因 cp1252/GBK 编码报错；若仍显示乱码，可手动执行 `chcp 65001`

## 环境要求

- Python 3.8 或更高版本
- 可选：`unzip`（`--verify zip` 时需要）

## 安装

```bash
git clone <仓库地址> ctfile-dl
cd ctfile-dl
chmod +x ctfile_dl.py
python3 ctfile_dl.py --version
```

无需安装第三方依赖。

## 快速开始

```bash
# 1. 只解析链接，确认可访问并查看文件名、大小
python3 ctfile_dl.py "https://url74.ctfile.com/f/12345678-1234567890-abcdef" \
    --passcode 1234 --probe

# 2. 下载到 ./downloads
python3 ctfile_dl.py "https://url74.ctfile.com/f/12345678-1234567890-abcdef" \
    --passcode 1234 --out ./downloads

# 3. 下载完成后校验 ZIP
python3 ctfile_dl.py "https://url74.ctfile.com/f/12345678-1234567890-abcdef" \
    --passcode 1234 --out ./downloads --verify zip
```

中断后重复执行同一条命令即可续传，无需额外参数。

## 图形界面

除命令行外，仓库提供基于 tkinter 的图形界面 `ctfile_gui.py`，下载内核与命令行完全一致，并覆盖命令行的全部参数，适合不便使用终端的场景。

启动方式：

```bash
python3 ctfile_gui.py
```

以包安装后也可直接运行入口命令：

```bash
python -m pip install .
ctfile-dl-gui
```

### 普通模式与高级模式

界面分两档，切换“界面模式”即可，窗口内容过多时可用鼠标滚轮上下滚动（Windows、macOS、Linux 均支持）。

普通模式：

- 分享链接：每行一个，也可用空格分隔多个
- 访问密码、access_pass（留空自动读缓存）
- 保存目录
- 并发连接、分块大小、下载线路、校验方式

高级模式在普通模式基础上增加：

- 限速、HTTP 代理
- 分块重试次数、超时秒数
- 自定义 User-Agent
- 日志文件（界面日志同时写入指定文件）
- 跳过 TLS 证书校验、忽略已有进度、完成后保留状态文件、跳过磁盘空间检查
- 缓存文件路径、不使用缓存

### 参数对照

| 界面控件 | 命令行参数 | 默认值 |
| --- | --- | --- |
| 分享链接 | `urls` | 无 |
| 导入清单 | `-i/--input` | 无 |
| 访问密码 | `--passcode` | 空 |
| access_pass | `--access-pass` | 空 |
| 不使用缓存 | `--no-cache` | 关闭 |
| 缓存文件 | `--cache-file` | `~/.config/ctfile-dl/session.json` |
| 保存目录 | `-o/--out` | `./downloads` |
| 并发连接 | `-c/--conns` | 2 |
| 分块大小 | `--chunk` | 4 |
| 分块重试 | `--retries` | 8 |
| 下载线路 | `--carrier` | 1（电信） |
| 限速 | `--limit-rate` | 不限 |
| 代理 | `--proxy` | 无 |
| User-Agent | `--user-agent` | 内置浏览器 UA |
| 超时 | `--timeout` | 30 |
| 跳过 TLS 证书校验 | `--insecure` | 关闭 |
| 忽略已有进度 | `--no-resume` | 关闭 |
| 完成后保留状态文件 | `--keep-state` | 关闭 |
| 跳过磁盘空间检查 | `--force` | 关闭 |
| 校验方式 | `--verify` | `size` |
| 解析链接（按钮） | `--probe` | 不解析 |

`--json`、`--quiet`、`--version` 属于命令行专用输出控制，界面不需要，版本号显示在窗口标题。

### 说明

- 配置保存在 `~/.config/ctfile-dl/gui.json`，Windows 下为 `%USERPROFILE%\.config\ctfile-dl\gui.json`，下次启动沿用
- 导入清单支持“链接 密码”同行写法与 `#` 注释，导入后仍可在界面上修改
- 点击停止或关闭窗口时，已下载的分块会保留，重新开始同一任务即可续传
- 图形界面与命令行一样不含人机验证绕过能力，遇到验证仍需按下文说明获取一次 access_pass
- Linux 需系统安装 tk 运行库：Debian/Ubuntu 执行 `apt install python3-tk`，Fedora 执行 `dnf install python3-tkinter`；Windows 官方 Python 安装包已自带
- 在没有图形环境的机器上（如纯 SSH 会话）请使用命令行版本

## 参数说明

| 参数 | 说明 |
| --- | --- |
| `urls` | 一个或多个分享链接 |
| `-i, --input FILE` | 清单文件，每行一个链接，链接后可用空格跟访问密码，`#` 开头为注释 |
| `--passcode` | 分享访问密码，也可写在链接的 `?p=` 参数中 |
| `--access-pass` | 浏览器中复制的 `access_pass` 票据，仅在服务端启用人机验证时需要 |
| `--no-cache` | 不读写 `access_pass` 缓存 |
| `--cache-file` | 缓存文件路径，默认 `~/.config/ctfile-dl/session.json` |
| `-o, --out` | 保存目录，默认 `./downloads` |
| `-c, --conns` | 并发连接数，默认 2，上限 8 |
| `--chunk` | 分块大小，单位 MB，默认 4 |
| `--retries` | 单个分块最大重试次数，默认 8 |
| `--carrier` | 下载线路：1 电信，2 联通，3 移动，7 北美，默认 1 |
| `--limit-rate` | 单任务总限速，例如 `500k`、`2m`、`1048576` |
| `--proxy` | 代理地址，例如 `http://127.0.0.1:7890` |
| `--user-agent` | 自定义 User-Agent |
| `--timeout` | 接口超时秒数，同时作为单分块下载超时（分钟）的基准，默认 30 |
| `--insecure` | 跳过 TLS 证书校验，仅用于自签名代理环境 |
| `--no-resume` | 忽略已有进度，从头下载 |
| `--keep-state` | 完成后保留 `.ctdl.json` 状态文件 |
| `--verify` | 校验方式：`none`、`size`（默认）、`zip` |
| `--force` | 跳过磁盘空间检查 |
| `--probe` | 只解析链接并输出文件信息 |
| `--json` | 以 JSON 输出结果 |
| `-q, --quiet` | 除错误外不输出 |
| `--log FILE` | 同时将日志写入文件 |
| `--version` | 显示版本号 |

## 关于访问密码与 access_pass

未设置密码的分享可直接下载，无需额外参数。

设置了密码的分享，城通服务端在近期启用了签名人机验证，验证结果无法由脚本自行生成，因此需要人工完成一次解锁，并把解锁后签发的票据交给本工具：

1. 用浏览器打开分享链接，输入访问密码，直到能看到文件名与大小；
2. 打开开发者工具的 Network（网络）面板，筛选 `api.ctfile.com`；
3. 在任一请求的 URL 中找到 `access_pass=v1.` 开头的参数值，复制到下一个 `&` 之前为止；
4. 传给 `--access-pass`。

票据有效期约 24 小时，本工具会按分享者 uid 缓存 20 小时，期间再次运行无需重复粘贴。票据以明文保存在本地缓存文件中（权限 600），请不要将该文件提交到版本库或分享给他人。可通过 `--no-cache` 关闭缓存，或 `--cache-file` 指定其他位置。

## 批量下载

清单文件示例：

```
# 每行一个链接，可带访问密码
https://url74.ctfile.com/f/12345678-1234567890-abcdef 1234
https://url74.ctfile.com/f/12345678-9876543210-fedcba
```

```bash
python3 ctfile_dl.py -i list.txt --out ./downloads --verify zip
```

单个链接失败不会中断整个批次，最终会输出失败清单；退出码见下节。

## 断点续传与状态文件

下载过程中会在目标文件旁生成 `<文件名>.ctdl.json`，记录分块大小与已完成分块；同时在下载目录生成临时分块文件 `<文件名>.partN`。续传要求分块大小与文件大小一致，修改 `--chunk` 后旧状态会自动失效并重新开始。

下载成功后状态文件与临时分块会被清理；使用 `--keep-state` 可保留状态文件，使用 `--no-resume` 可强制重新下载。

## 速率与并发说明

城通游客档位通常对单连接限速并限制并发，2 个连接是稳定值。增加 `--conns` 可能触发大量 503 与重试，实际速度未必提升，建议保持默认。下载速度还受线路与节点影响，同一文件在不同时段可能差别很大；遇到明显限速时可稍后重试以命中较快的节点。

本工具不修改任何服务端参数，所有速率均来自服务端策略。

## 退出码

| 退出码 | 含义 |
| --- | --- |
| 0 | 全部任务成功（或 `--probe` 解析成功） |
| 1 | 存在失败任务，详见输出或 `--json` 结果 |
| 130 | 用户中断，已保存断点 |

## 已知限制

- 仅支持 `/f/` 形式的单文件分享，不支持文件夹分享页的批量列出与下载
- 不支持需要登录或会员权限才能下载的链接
- 不绕过人机验证，涉及密码的分享需要人工提供一次 `access_pass`
- 不做内容级校验；`--verify zip` 仅能发现 ZIP 结构损坏，非 ZIP 文件只校验大小
- 分块并发依赖 HTTP Range 支持，若服务端不再返回 206，下载会失败并给出提示

## 构建可执行文件

不需要 Python 环境的单文件可执行程序可用 PyInstaller 构建，仓库已提供 spec 与构建脚本。

Windows 8 及以上（64 位，产物 `dist\ctfile-dl.exe` 与 `dist\ctfile-dl-gui.exe`）：

```bat
build_exe.bat
```

Windows 7 SP1（32 位 Python 3.8.10 + PyInstaller 5.13.2，产物同上两个文件）：

```bat
build_exe_win7.bat
```

macOS / Linux（产物为当前平台的可执行文件，PyInstaller 不支持跨平台交叉构建）：

```bash
./build_exe.sh
```

等价的通用命令：

```bash
python -m pip install pyinstaller
python -m PyInstaller --noconfirm --clean ctfile_dl.spec
python -m PyInstaller --noconfirm --clean ctfile_gui.spec
```

注意：

- 构建产物为单文件，不依赖 Python 环境，也无需安装 curl
- 未签名的一体化可执行文件可能被杀毒软件误报，必要时自行签名或改用源码运行
- 图形界面产物为 `ctfile-dl-gui`（Windows 下为 `ctfile-dl-gui.exe`），打包为窗口程序，不弹出控制台
- 仓库附带 `.github/workflows/release.yml`，推送 `v*` 标签后会自动构建五个平台产物并创建 GitHub Release 附加文件

也可以按标准 Python 包安装，安装后获得 `ctfile-dl` 命令与 `ctfile-dl-gui` 图形界面入口：

```bash
python -m pip install .
ctfile-dl --version
```

## 发布到 GitHub Releases

仓库自带的工作流会在推送形如 `v2.2.0` 的标签时执行以下流程：

1. 在 Windows（x64、x86 两套）与 Linux 上分别跑离线测试
2. 用 PyInstaller 构建命令行与图形界面两套产物：`ctfile-dl-win-x64.exe`、`ctfile-dl-gui-win-x64.exe`、`ctfile-dl-win7-x86.exe`、`ctfile-dl-gui-win7-x86.exe` 与 `ctfile-dl-linux-x86_64.tar.gz`
3. 自动创建 GitHub Release，附加上述五个文件并生成变更说明

```bash
git tag v2.3.0
git push origin v2.3.0
```

也可在 Actions 页面手动触发 `build-and-release` 工作流，此时只上传构建产物，不创建 Release。

## 测试

仓库包含离线测试，不访问网络，使用本地文件模拟直链：

```bash
python3 tests/test_offline.py
python3 tests/test_gui_import.py
```

覆盖用例：断点续传后内容一致、`--no-resume` 全量重下、503 重试恢复、持续失败时保留断点并返回失败、连续限流页面触发整体中止；另有一个不依赖图形环境的 GUI 模块导入测试（缺少 tkinter 时自动跳过）。

## 目录结构

```
ctfile-dl/
├── ctfile_dl.py                      # 命令行主程序与下载内核
├── ctfile_gui.py                     # 图形界面
├── tests/
│   ├── test_offline.py               # 离线测试
│   └── test_gui_import.py            # GUI 模块导入测试
├── setup.py                          # 标准包安装与入口点
├── pyproject.toml                    # 构建后端声明
├── ctfile_dl.spec                    # 命令行版 PyInstaller 配置
├── ctfile_gui.spec                   # 图形界面版 PyInstaller 配置
├── build_exe.bat                     # Windows 8+ 构建脚本
├── build_exe_win7.bat                # Windows 7 x86 构建脚本
├── build_exe.sh                      # macOS / Linux 构建脚本
├── .github/workflows/release.yml     # 多平台构建与 Release 发布
├── README.md
├── LICENSE
└── .gitignore
```

## 隐私说明

- 本工具只与 `api.ctfile.com` 及服务端返回的下载直链通信，不上报任何使用数据
- 本地缓存文件保存 `access_pass` 票据，属于敏感凭据，注意保护
- `--log` 输出的日志可能包含文件名与直链，分享日志前请自行检查

## 贡献

欢迎提交 Issue 与 Pull Request。提交前请确保：

- 不包含任何真实分享链接、访问密码或 `access_pass` 票据
- 不引入绕过付费、广告或验证机制的代码
- 通过 `python3 tests/test_offline.py`

## 更新记录

### 2.4.0

- 图形界面新增普通模式与高级模式切换，高级模式开放命令行的全部参数
- 高级模式支持限速、代理、分块重试次数、超时、User-Agent、日志文件、跳过 TLS 证书校验、忽略已有进度、完成后保留状态文件、跳过磁盘空间检查、缓存文件路径与不使用缓存
- 界面改为可滚动布局，鼠标滚轮在三个平台上均可滚动，窗口缩小到最小值时控件不会被挤压
- 新增清单导入按钮，支持“链接 密码”同行写法与注释行；同一批链接可逐行指定不同密码
- 修复日志文件路径在下载线程中被读取导致的异常，日志写入改为独立文件句柄
- README 增加界面与命令行参数对照表

### 2.3.0

- 新增 tkinter 图形界面 `ctfile_gui.py`，覆盖解析、下载、停止、续传、进度与速度显示
- 图形界面支持多链接共用密码、保存目录记忆、并发与分块、线路、校验方式、限速与 HTTP 代理设置
- 新增 `ctfile_gui.spec`、`ctfile-dl-gui` 安装入口，构建脚本与 GitHub Actions 一并产出图形界面可执行文件
- 修正接口返回 4xx 时的错误解析：现在会读取响应体中的 `code` 与 `msg`，提示具体原因而不是只显示 `HTTP Error`
- 修正链接输入解析：同一行内以空格分隔的多个链接现在可以被正确拆分
- 新增 GUI 模块导入测试

### 2.2.1

- 修复 Windows 控制台默认 cp1252/GBK 编码下输出中文触发 `UnicodeEncodeError` 的问题
- 启动时自动把 Windows 控制台代码页切换为 65001，并按 UTF-8 输出，CI 与 Win7 实机均不再中断
- Linux CI 改用 ubuntu-22.04 + Python 3.8，保证发布产物基于较老的 glibc，兼容更多发行版

### 2.2.0

- 下载实现改为纯 Python（http.client/urllib），移除对系统 `curl` 的依赖，Windows 7 无需额外安装下载工具
- `--limit-rate` 由透传 curl 改为内置令牌桶限速，按任务总量计算
- 新增 Windows 7 SP1 x86 构建脚本 `build_exe_win7.bat`（Python 3.8.10 32 位 + PyInstaller 5.13.2）
- GitHub Actions 工作流扩展为 Windows x64、Windows 7 x86、Linux 三套产物，并在打包前跑离线测试
- README 增加平台支持矩阵与 Windows 7 注意事项

### 2.1.0

- 许可证由 MIT 改为 GNU General Public License v3.0 or later
- 新增 `setup.py` 与 `pyproject.toml`，支持 `pip install .` 安装 `ctfile-dl` 命令
- 新增 `ctfile_dl.spec`、`build_exe.bat`、`build_exe.sh`，支持用 PyInstaller 构建单文件可执行程序
- 新增 GitHub Actions 工作流，在 Windows 环境自动构建 `.exe` 产物
- 源码移除注释与文档字符串，说明性内容统一放在 README

### 2.0.0

- 新增 `--input` 清单文件、多链接批量下载与失败汇总
- 新增 `access_pass` 本地缓存，按分享者 uid 复用，默认 20 小时
- 新增 `--proxy`、`--limit-rate`、`--user-agent`、`--insecure`、`--carrier`
- 新增 `--json`、`--quiet`、`--log`、`--verify`、`--chunk`、`--retries`、`--no-resume`、`--keep-state`、`--force`
- 新增磁盘空间检查、退出码约定、单分块失败后继续其他分块
- 新增限流页面识别：HTTP 200 但内容为错误页时按限流退避并更换直链，连续失败整体中止
- 状态文件升级为带版本号格式，分块大小变更时自动失效
- 补充离线测试与免责声明

### 1.0.0

- 初始版本：链接解析、密码分享支持、双连接分块下载、断点续传

## 许可证

本项目采用 GNU General Public License v3.0 or later（GPL-3.0-or-later），完整条款见 `LICENSE`（GNU GPL 第 3 版原文）。

在 GPLv3 下：

- 你可以自由使用、复制、修改和再分发本软件，包括商业使用
- 分发本软件或其修改版本时，必须一并提供完整源代码，并同样以 GPLv3（或更高版本）授权
- 必须保留版权声明与许可证文本，修改过的文件需注明已修改
- 本软件不提供任何担保，具体免责条款以 `LICENSE` 中的“NO WARRANTY”部分及本文档开头的免责声明为准

若不接受 GPLv3 条款，则不得使用或分发本软件。
