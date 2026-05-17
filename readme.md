# 伪 SJIS 编译工具

本项目用于把 `src/*.txt` 中的 UTF-8 文本编译为伪 SJIS 字节文件。

## 使用方法

```bash
python3 build/build.py
```

脚本会先根据 `mapping.txt` 重新生成 `build/mapping.json`，然后读取 `src/` 目录下的同名 `.txt` 文件，输出到 `output/` 目录。

反编码命令：

```bash
python3 build/debuild.py
```

反编码脚本会读取 `output/` 目录下的伪 SJIS `.txt` 文件，按 `build/mapping.json` 还原为 UTF-8 文本，并输出到 `debuild/` 目录。

默认路径：

| 类型 | 路径 |
| --- | --- |
| 映射源文件 | `mapping.txt` |
| 生成的映射文件 | `build/mapping.json` |
| UTF-8 输入目录 | `src/` |
| 伪 SJIS 输出目录 | `output/` |
| 反编码 UTF-8 输出目录 | `debuild/` |

也可以通过参数覆盖默认目录：

```bash
python3 build/build.py --src-dir src --out-dir output
```

## 扩展映射表

`build/mapping.json` 会保留旧版字段 `mapping`、`candidates`，同时生成 `schema_version`、`metadata`、`entries`，便于后续工具按稳定结构读取。

如需追加或覆盖字符映射，可以新建 `build/mapping.extra.json`，格式参考 `build/mapping.extra.example.json`：

```json
{
  "schema_version": 1,
  "entries": [
    {
      "char": "例",
      "primary_hex": "FA 40",
      "candidate_hex": ["FA 40"],
      "replace": true
    }
  ]
}
```

再次运行 `python3 build/build.py` 时，脚本会自动合并 `mapping.txt` 和 `build/mapping.extra.json` 后重新生成 `build/mapping.json`。

## 打包

打包脚本使用 PyInstaller 生成独立可执行文件，产物包含 Python 运行时，可在没有 Python 环境的同平台机器上运行。PyInstaller 不能直接跨系统打包：Linux 上生成 Linux 可执行文件，Win11 上生成 `.exe`。

Linux 打包：

```bash
python3 -m venv .venv-build
.venv-build/bin/python -m pip install pyinstaller
.venv-build/bin/python build/package.py --clean
```

Win11 打包：

```bat
build\package-win.bat
```

也可以在 Win11 的 PowerShell/CMD 中手动执行：

```bat
py -3 -m venv .venv-build
.venv-build\Scripts\python.exe -m pip install --upgrade pip pyinstaller
.venv-build\Scripts\python.exe build\package.py --clean
```

如果使用 GitHub，可以手动触发 `.github/workflows/package-windows.yml`，它会在 `windows-latest` 上生成 Win11 x64 可执行文件并上传 artifact。

Linux 打包产物：

| 工具 | 路径 | 作用 |
| --- | --- | --- |
| 编码工具 | `dist/pseudo-sjis-build` | 等价于 `python3 build/build.py` |
| 反编码工具 | `dist/pseudo-sjis-debuild` | 等价于 `python3 build/debuild.py` |

Win11 打包产物：

| 工具 | 路径 | 作用 |
| --- | --- | --- |
| 编码工具 | `dist\pseudo-sjis-build.exe` | 等价于 `python build\build.py` |
| 反编码工具 | `dist\pseudo-sjis-debuild.exe` | 等价于 `python build\debuild.py` |

运行独立程序时，在项目根目录执行。

Linux：

```bash
./dist/pseudo-sjis-build
./dist/pseudo-sjis-debuild
```

Win11：

```bat
dist\pseudo-sjis-build.exe
dist\pseudo-sjis-debuild.exe
```

## 支持的 UTF-8 字符

当前编译器支持 9508 个 UTF-8 字符：

| 来源 | 数量 | 说明 |
| --- | ---: | --- |
| `mapping.txt` 明确映射字符 | 369 | 这些字符会按 `build/mapping.json` 中的伪 SJIS HEX 字节输出 |
| CP932 可编码字符 | 9408 | 未在映射表中的非 ASCII 字符，如果 Python `cp932` 编码支持，会直接按 CP932 输出 |
| ASCII 字符 | 128 | ASCII 字符会按单字节原样输出；其中 23 个也在映射表中显式声明 |
| 总支持字符并集 | 9508 | 去重后的总量，包含映射表字符、CP932 字符和 ASCII 字符 |

映射表目前包含 370 个伪 SJIS 候选码位，对应 369 个不同 UTF-8 字符。其中 `掩` 有两个候选码位：

| 字符 | 候选码位 | 默认使用 |
| --- | --- | --- |
| `掩` | `90 4A`, `9A A5` | `90 4A` |

映射表中有 100 个字符不属于 Python CP932 可编码字符集，但可以通过伪 SJIS 映射正常编译：

```text
彻冻伙话离啡们厌让视寻软罢呜为乌她发嚣灵丽泫纯论踩聋过呐样结环现动贯转错阔飘坚给啊伫压连仅刚伤你毕么进终线跑沉开甩传渐肮请这绝歧远丝还场达强缚份劲说责实忆风吧吗咖态两间谅脏嗯种头经每偷烂脑飞紧绕时讨对
```

`mapping.txt` 明确支持的 369 个字符如下：

```text
.012<>ACHMPRT\aeimnpsv|。，？…「」『』一三上下不与世丝两个中为主丽么之乌也了事于交人什仅今从以们仰任份伙会传伤伫但住体何你依便保信候借做偷像先入全其具再冷冻出分切刚到制前剩力加动劲勉化占即却压厌厚原去又反发受叛口句只同后向吗君吧听呐呜和咖哦啊啡喝喧嗯嚣回在地场坚埋声天失头女她如子存孤孩实家密寒对寻将少就尽差己已希广底度开弃式引强当彻得心忆忍忘快态悲情想愈意感我所手打找把抑抛抬持据接掩握擎放方无日旦时春是暖曾最有望未机束来杯果架柔样次欲歉正歧每毕永求沉没泣泥泪泫深渐温源灵点烂然片犯环现理用甩由界留痛白的目直相真眼着睹瞬知碎离种稍空立竟竭算粉粹糊紧纯线终经结绕给绝缚罢罪美而耐耳聋肮肯背胸脏脑脚自至般苦落藏融被要视誓讨让论话说请谅责贯走起越跑踩身转软达过还这进远连逃逞道避那部都里重野错间阔雪零震面音风飘飞粘黑
```

<!-- disable-list:start -->
`mapping.txt` 目前不支持的 2 个字符如下：

```text
,儿
```
<!-- disable-list:end -->

如果输入文本中出现既不在映射表中、也不能用 CP932 编码的字符，脚本会停止并报告字符及其位置。
