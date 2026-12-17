# 卷积模块变更与验证

2026-12-17 在 WSL 复核。对比基线为团队主线 `82bee24`。卷积计算、寄存器和波形读法见[卷积模块说明](../conv_lab.md)。

## 变更范围

原有系统可以从中间特征开始运行池化和全连接。完整网络模式从样本 0000 的 784 个量化输入字节开始，按下表顺序由 E203 发出七次启动命令。两组特征 RAM 交替读写，每层完成后切换输入区。

|操作号|硬件运算|输入区 → 输出区|写回字节|
|---|---|---|---:|
|5|Conv1 + ReLU|0 → 1|3456|
|0|Pool1|1 → 0|864|
|6|Conv2 + ReLU|0 → 1|1024|
|1|Pool2|1 → 0|256|
|2|FC1 + ReLU|0 → 1|120|
|3|FC2 + ReLU|1 → 0|84|
|4|FC3|0 → 1|10|

- [conv.v](../../rtl/ip/conv.v) 复用一套控制器，Conv1 启用 6 路，Conv2 启用 16 路。启动时缓存逐通道权重，计算时广播同一输入，各路分别乘加。共享激活流水线按通道串行写回。早期独立 Conv1 实验位于 rtl/conv1_serial.v 与 rtl/conv1_par.v。
- [ops.v](../../rtl/ip/ops.v) 和 [lenet_icb_reg.v](../../rtl/ip/lenet_icb_reg.v) 增加操作号 5、6，并映射到 ROM 层号 0、1。保留原有 0–4 的含义。写地址由 10 位扩成 12 位以覆盖 Conv1，外部测试平台也需接收完整 12 位。原有池化、全连接、激活、RAM 和 ROM 的模块源码沿用主线。
- [main.c](../../firmware/lenet/src/main.c) 的 full 模式执行完整网络并输出最高分的类别。[bench.h](../../firmware/lenet/src/bench.h) 用 E203 的 mcycle 比较 C 和硬件结果。[bench.cpp](../../sim/bench.cpp) 通过串口引脚解码固件输出。构建入口会生成独立固件，仓库内已有的 ram.hex 可能对应其他模式。
- [tb_conv_icb.sv](../../tb/tb_conv_icb.sv) 逐点检查累加与最终写回。[check_conv_torch.py](../../tools/check_conv_torch.py) 使用同一批整数参数，以 PyTorch 双精度卷积复核。两者均对照已导出的整数参考文件。
- [check_conv_wave.py](../../tools/check_conv_wave.py) 从本项目 Icarus 生成的 VCD 读取上升沿前的信号，检查操作顺序、存储区、重复写、写回值、写回数量与计时。预设时钟周期 20 ns，IP 和系统 VCD 的时间单位分别为 ps 和 ns。

## 先选验证范围

| 问题 | 样本和检查内容 | 成功标志 |
|---|---|---|
| 卷积算对了吗 | 10 张 × 2 层。每层独立输入，核对 INT32 累加值和 INT8 激活结果各 44,800 个 | [20 组 PASS](conv.log) |
| 原有算子还能工作吗 | 10 张 × 5 层。两次池化、三次全连接，独立加载各层输入 | [10 samples x 5 layers](regression.log) |
| 七层能连续跑完吗 | 样本 0000。从 784 个输入开始，真实传递中间特征，检查串口结果 | [FULL=7](full.log) |
| 七层中间数据正确吗 | 样本 0000。检查完整 VCD 的七层操作顺序、存储区、5,814 次写回地址和数据 | [七行 PASS](wave.log)，文件前两行另属卷积 IP |
| 两层卷积加速多少 | 样本 0000。E203 在 RTL 仿真中运行 C 和硬件两条路径并逐值比对 | [BENCH_OK](bench.log) |

整网 VCD 覆盖每层写回，卷积 IP 测试额外检查激活前的 INT32 累加值。只看到 `FULL=7` 时尚未完成七层写回检查。10 张单层测试也不能当成 10 张整网串联测试。

![按系统波形绘制的七层运行时间及写回量](network-timing.svg)

图中绿色表示两层卷积，蓝色表示池化和全连接。时间取自 [wave.log](wave.log) 最后七行。每段长度按 `done_sample − launch` 绘制，包含完成信号的采样间隔，和单独统计的忙周期相差一拍。

## 文件清单

以下是原始卷积提交 `7ebbf42` 相对 `82bee24` 的 39 个文件。加号表示新增，星号表示改动。按目录缩进拼接路径。已有的 `sim/check_layers.svh`（layers 模式）、`software/conv_int8.c`、`rtl/ip/activation.v`、池化、全连接、特征 RAM 和权重 ROM 直接复用。

```text
项目根目录
  * .gitignore                    本地构建和波形忽略规则
  * README.md                     项目入口
  docs/
    + conv_lab.md                 计算示例、硬件结构和固件调度
    + conv1_verification.md       早期串行与并行对比
    conv_evidence/
      + README.md                 本指南
      + conv.log                  两层卷积逐样本结果
      + wave.log                  IP 与整网写回
      + full.log                  整网串口
      + bench.log                 计时结果
      + regression.log            回归汇总
  rtl/
    + conv1_serial.v              独立串行实验
    + conv1_par.v                 独立六路实验
    ip/
      + conv.v                    整网使用的双层卷积核心
      * ops.v                     选择算子
      * lenet_icb_reg.v           ICB 寄存器与数据通路
  firmware/lenet/
    * Debug/makefile              固件构建
    src/
      * main.c                    写输入、逐层启动和分类
      + bench.h                   mcycle 计时和结果比较
  tb/
    + tb_conv1.v                  早期实验测试台
    + tb_conv_icb.sv              两层卷积自检
  sim/
    + run_conv1.sh                早期实验入口
    + run_conv.sh                 双层 IP 入口
    + conv.gtkw                   GTKWave 信号布局
    * tb_lenet_ops.sv             池化和全连接回归
    * run_boot_icb.sh             构建固件、运行系统仿真
    * sim_sys_tb.sh               Linux 编译清单
    * sim_sys_tb.cmd              Windows 编译清单
    * sys_tb_top.sv               系统测试顶层
    * check_boot_icb.svh          启动和接口检查
    + compile_bench.sh            构建 Verilator 测速程序
    + bench_top.v                 测速仿真顶层
    + bench.cpp                   时钟、复位和串口解码
  tools/
    + gen_vectors.py              早期测试向量
    + check_rounding_bug.py       舍入差异定位
    + check_conv_torch.py         PyTorch 整数操作数对照
    + check_conv_wave.py          解析两种 VCD
    * lenet_inputs.py             生成固件输入
  gowin_prj/
    * README.md                   工程约束与板测准备
    * lenet_31002.gprj            将卷积核心加入高云工程
```

## 环境准备

使用 Ubuntu 22.04 或 WSL 的 Bash。新环境可先在空目录中运行以下命令。

```bash
git clone --branch feature/conv-validation https://github.com/woniu0413-ctrl/lenet-risv-accelerator.git
cd lenet-risv-accelerator
```

已有仓库时进入仓库根目录，不必重新训练或生成数据。保留 `data/weights/int8` 和 `data/test_vectors/int8`。下列步骤可独立运行，先完成公共准备。

```bash
cd "$(git rev-parse --show-toplevel)"
mkdir -p build
export TMPDIR="$PWD/build"
set -o pipefail
```

第一次安装可按需要选用下列命令。只看卷积 IP 时只需 Icarus Verilog 和 Python 3，图形查看还需 GTKWave。服务器没有图形桌面时可只运行自动核对。

```bash
sudo apt update
sudo apt install build-essential iverilog gtkwave python3 python3-venv verilator
python3 -m venv build/torch-env
source build/torch-env/bin/activate
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
```

复核用 PyTorch 2.11.0+cpu、Verilator 4.038 和 xPack RISC-V GCC 13.3。已有 PyTorch 的电脑可以直接用对应解释器运行第 1 步。若 PyTorch 安装在 Windows，可在资源管理器中打开项目根目录，复制 `tools/check_conv_torch.py` 的完整路径。在 Windows PowerShell 里运行 `& "解释器的完整路径" -B "脚本的完整路径"`，其余命令仍在 WSL 执行。系统仿真需要 `riscv-none-elf-` 前缀工具。将 xPack 工具链解压到可读目录后，把下面的绝对路径换成实际安装位置。

```bash
export PATH="/opt/xpack-riscv-none-elf-gcc-13.3.0-2/bin:$PATH"
command -v iverilog vvp gcc g++ make python3 verilator
riscv-none-elf-gcc --version
verilator --version
```

若本机把 Verilator 解包在项目的 `build/vlt`，先运行下面两行。使用系统安装时跳过。

```bash
export PATH="$PWD/build/vlt/usr/bin:$PATH"
export VERILATOR_ROOT="$PWD/build/vlt/usr/share/verilator"
```

### 1. 对照 PyTorch 和电脑端 C

```bash
python3 tools/check_conv_torch.py
gcc -std=c99 -O2 -Wall -Wextra -Werror software/{conv_int8,pool_int8,fc_int8,lenet_int8,test_lenet}.c -o build/test_lenet
build/test_lenet
```

预期 PyTorch 两行 PASS，分别为 `conv 1 points 34560` 和 `conv 2 points 10240`。C 最后输出 `All full-network INT8 layer checks passed.`。两项可分别运行。

### 2. 运行卷积 IP 并打开波形

```bash
bash sim/run_conv.sh
python3 tools/check_conv_wave.py
gtkwave build/conv.vcd sim/conv.gtkw
```

先检查 `build/conv.log` 有 20 行 PASS，再看自动波形检查的两行。VCD 只保存样本 0000。下表给出按上升沿看到的时间，脚本统一换算为 ns。

| 层 | 接受启动 | 第一次写回 | 采到 done | 写回数 |
|---|---:|---:|---:|---:|
| Conv1 | 31550 | 35170 | 437790 | 3456 |
| Conv2 | 472510 | 523630 | 738150 | 1024 |

![样本 0000 的 Conv1 和 Conv2 第一组写回](conv-writeback.svg)

上图按 `build/conv.vcd` 的时钟上升沿采样值绘制。低电平期间用横线表示写数据无效。在 523670 ns，Conv2 的写地址为 128，写回值为 4，对应[第三张输出图的左上角](../conv_lab.md)。

在 GTKWave 将光标移到 Conv1 第一次写回附近，放大到约 200 ns。每个时钟周期 20 ns，按上升沿之前的有效信号读数。

```text
写回顺序        第1拍  第2拍  第3拍  第4拍  第5拍  第6拍
wr_en              1     1     1     1     1     1
wr_addr            0   576  1152  1728  2304  2880
对应输出通道        0     1     2     3     4     5
```

保存波形截图时分别截取启动、连续写回和结束三个区间，保留时间标尺和信号名。观察 `tap` 遍历窗口、`pos` 切换空间位置。测试台的 `product` 固定显示通道 0，`sum` 跟随 lane。检查数据时只在 `wr_en=1` 读取 `wr_data`。信号跳变时刻和采样沿可能不同。

可选的早期实验运行 `bash sim/run_conv1.sh`。检查两个实现各 10 张样本均出现 `3456/3456` 且没有 FAIL。它会重写 `results/conv_validation/` 下的同名报告，保留旧报告时请先复制。详见[早期对照](../conv1_verification.md)。

### 3. 分开检查原算子、处理器启动和层间连接

```bash
(cd sim && iverilog -g2012 -s tb_lenet_ops -o ../build/ops ../rtl/ip/*.v tb_lenet_ops.sv && vvp ../build/ops)
bash sim/run_boot_icb.sh boot
bash sim/run_boot_icb.sh layers
```

依次查找 `PASS: 10 samples x 5 layers`、`ICB_PASS` 和 `UART=7,7`。最后一项从中间特征开始，单独跑 FC3 和 Pool2 到 FC3 两条路径。

### 4. 从图像运行整网，再核对七层波形

```bash
bash sim/run_boot_icb.sh full | tee build/full.log
work=$(sed -n '1s/^构建目录 //p' build/full.log)
test -n "$work" && test -s "$work/sim/waveout.vcd" &&
    python3 tools/check_conv_wave.py --full "$work/sim/waveout.vcd"
```

先确认 `PASS: FULL=7`，再确认 `relu1 → pool1 → relu2 → pool2 → relu3 → relu4 → fc3` 各有一行 PASS。对照[记录](wave.log)逐行核对写回数量。串口使用 115200、8N1。查看系统波形用 `gtkwave "$work/sim/waveout.vcd"`，定位 `u_lenet_icb_reg` 下的 op、bank、wr_en、wr_addr 和 wr_data。要核对串口，再搜索 uart_tx。

### 5. 运行 E203 软硬件测速

```bash
bash sim/run_boot_icb.sh bench | tee build/bench.log
bench_work=$(sed -n '1s/^构建目录 //p' build/bench.log)
```

每层名称下的四行数字依次为 C 周期、启动到返回周期、含传输周期和 IP 忙周期。前三项读 mcycle，最后一项读加速器寄存器。两层输出都与 C 一致且各自含传输加速至少 10 倍才通过。核对最后的 `BENCH_OK`。

每次系统仿真使用独立目录。整网镜像为 `$work/firmware/lenet/Debug/ram.hex`，测速镜像为 `$bench_work/firmware/lenet/Debug/ram.hex`。保留两个目录，按[高云工程说明](../../gowin_prj/README.md)分别准备上板。

## 常见问题

| 现象 | 优先检查 |
|---|---|
| Python 找不到 torch | 在运行脚本的同一个终端执行 `python3 -c 'import torch; print(torch.__version__)'`，确认虚拟环境和解释器。不要使用 `python3 -O`，它会关闭断言。 |
| 找不到交叉编译器或 make 失败 | 核对命令前缀，查看首行构建目录下的 `build.log`。检查工具链的 bin 是否在 PATH 中。 |
| 波形找不到层或时间不符 | IP 用默认参数，系统用 `--full`。两种 VCD 的层级和时间单位不同。每次运行后重新取得目录。 |
| 波形地址跳跃 | 先检查通道间隔和 BANK。Conv1 地址间隔 576，Conv2 间隔 64，按写地址查参考文件。 |
| 只有启动信息或类别不符 | 先跑 boot，再跑 layers，核实是否选中 full 镜像。检查构建目录中的 `sim/run.log` 和 `sim/uart_model.log`，区分引脚解码与模型消息。 |
| bench 编译失败 | 查看测速构建目录的 `sim/compile.log`。确认 g++、make 和 Verilator 可用，避免混用不同版本的 VERILATOR_ROOT。 |

## 计时结果和适用范围

|样本 0000|C 周期|启动至返回|含传输周期|IP 忙周期|含传输加速|按 50 MHz 折算 C / 硬件|
|---|---:|---:|---:|---:|---:|---|
|Conv1|2947664|20358|58557|20311|50.34×|58.95328 / 1.17114 ms|
|Conv2|4780480|13318|30349|13281|157.52×|95.60960 / 0.60698 ms|

硬件总耗时包含输入写入、配置、等待和全部读回。两层合计 7728144 / 88906 = 86.92×，分别独立测量，排除串口打印和结果比较。计数来自 E203 RTL 仿真，毫秒为换算值。板上资源、时序收敛、真实 UART 和实板耗时待验证。单样本测速和整网分类不能推断整个数据集的性能。

[卷积逐点日志](conv.log) · [系统 UART 日志](full.log) · [E203 测速日志](bench.log) · [回归汇总](regression.log)
