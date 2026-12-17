# 卷积模块独立复核

本目录用于本地仿真复测，沿用现有高云工程，启用可选的 LENET_RAW_BENCH 接口时只运行独立卷积。默认配置保留 INT8 路径，脚本在临时目录生成固件，不覆盖已有镜像和参考向量。运行路径从仓库根目录开始。每次执行在 build 下生成新目录并打印绝对路径，保存路径后再做下一步。临时目录里保存编译日志、波形、逐个地址的写回记录、计时和固件镜像，勿直接把实验镜像下载到板上。

[报告 PDF](../../docs/conv_report/LeNet-convolution.pdf) · [复测结果](evidence/README.md) · [样本波形使用说明](../../docs/conv_report/README.md)

## 运行

依赖 Python 3、Icarus Verilog、Verilator、make、g++ 和 xPack riscv-none-elf-gcc。参考[环境准备](../../docs/conv_evidence/README.md)。除 torch_check.py 外不需要安装 Python 扩展。推荐顺序执行以控制负载。

```bash
mkdir -p build
export TMPDIR="$PWD/build"
export PATH="/opt/xpack-riscv-none-elf-gcc-13.3.0-2/bin:$PATH"
if test -x build/vlt/usr/bin/verilator; then
  export PATH="$PWD/build/vlt/usr/bin:$PATH"
  export VERILATOR_ROOT="$PWD/build/vlt/usr/share/verilator"
fi
python3 sim/conv_audit/numeric.py
# 替换成刚才生成的 conv-100-... 目录，使用安装了 torch 的解释器
python3 sim/conv_audit/torch_check.py build/conv-100-实际后缀
python3 sim/conv_audit/numeric.py --stress
python3 sim/conv_audit/waves.py
python3 sim/conv_audit/waves.py --raw
python3 sim/conv_audit/run.py fused full raw
```

可在最后一条命令中只写一种模式。脚本默认并发运行 10 份 SoC，较慢的主机可降低 run.py 末尾的 max_workers。Windows 上也可使用安装了 PyTorch 的解释器，分别传入 WSL 共享路径中的 torch_check.py 和样本目录。

## 每一步证明了什么

1. numeric.py 从 data/c_eval 的测试集按原始顺序取前 100 张，单独用 Python 整数循环生成参考。前 10 张与已有输入、池化和卷积文件对照。每张分别向 Conv1 和 Conv2 注入参考输入，独立运行 tb_conv_icb.sv 中的比较逻辑。使用 torch_check.py 从原始像素重新计算 PyTorch 双精度卷积和池化，核对全部参考。此处不运行全连接或分类。--stress 分别给两层注入 16 组定向和随机输入，结果见 stress.csv。
2. waves.py 对原始 10 张逐个生成 IP VCD，解析上升沿前的信号。state=5 时按 lane × area + pos 检查各 INT32 累加值，wr_en 时检查写回地址、存储区和激活后字节。分别建立集合防止漏写或重复。每层核对忙周期、完成时间和操作顺序。--raw 单独构建 32 位直出版本，检查 raw_out 数值及 18583、13089 两层忙周期。波形查看可运行 `gtkwave 生成目录/sample_0000/conv.vcd sim/conv.gtkw`。
3. run.py 每种模式只编译一次 Verilator 模型。为每张图用 make 的 SAMPLE_DIR 单独构建固件，检查镜像与二进制逐字节一致、十份固件摘要不同。仿真模型增加写回旁路观察和串口结束条件，记录在各样本下的 sim/writes.log 与 run.log。按操作号、目标 RAM、地址和参考数据逐次比较，禁止重复或少写。计数来自 E203 的 mcycle 和硬件 CYCLES，不用电脑运行仿真耗时。CSV 最后一列 speedup 是 C 周期除以含传输周期。

| 模式 | 运算范围 | 参考值及限制 |
|---|---|---|
| fused | 原有 C 与 IP 均包含重新量化和 ReLU | Conv1 读 input，Conv2 读标准 pool1。两层独立，分别核对 relu1 和 relu2。 |
| raw | 卷积与偏置，输出 INT32 | 编译时定义 LENET_RAW_BENCH，用 SEND 直写替代激活流水线。conv.v 和 ops.v 显式引出 raw_out，lenet_icb_reg.v 增加 3456 × 32 位同步存储和读回。逐项核对 conv1_acc、conv2_acc。保留原乘加及权重加载逻辑。 |
| full | E203 从图像运行整网 | 比较七层写回和串口类别。int8 是量化参考预测，label 是真实标签。分类准确性应比较 uart 与 label。这里的监视器不生成整网 VCD。 |

## 计时边界

两种测速均使用 E203 和 -O2，新输入在计时前已在片上。硬件总周期含输入写入、寄存器配置、启动和轮询、结果读回。kernel 只计 run_layer 调用，busy 只计 IP 忙周期。比较和打印排除在计时之外。任一层未达到 10 倍或出现数值差异时应检查日志，不能仅凭仿真进程退出就判通过。

raw 使用 raw_measure.inc 的 32 位 C 循环，已校验导出偏置和乘积和不会溢出。受 DTCM 容量限制，按输出通道分块读回及计算，累加计时区间，包含各段读计数器的开销。fused 使用原始 C 的 64 位累加和 8 位输出。两种方案中 C 循环、结果宽度和传输方式不同，不能将两者耗时相减来推算 ReLU 耗时。raw 使用独立编译配置，已在 E203 仿真复核，尚未完成综合。只对 OP 5、6 有效。先等待 DONE 再选相反 BANK 读回。上板时需同时在高云工程定义 LENET_RAW_BENCH 并选用 raw 的 ram.hex。默认模式不启用该宏，不得将 raw 与 full 混用。

## 读图例子

样本 0000 的 Conv2 第三张输出图左上角，目标下标 2 × 64 + 0 = 128。以下是从 IP 波形实际提取的上升沿采样值。SEND 阶段的 sum 对应本拍送入激活流水线的通道，wr_data 对应三拍前的通道。

| ns | lane | sum | wr_en | 写地址 | 写数据 |
|---:|---:|---:|---:|---:|---:|
| 523570 | 0 | -30317 | 0 | — | — |
| 523590 | 1 | -74664 | 0 | — | — |
| 523610 | 2 | 4070 | 0 | — | — |
| 523630 | 3 | -6520 | 1 | 0 | 0 |
| 523650 | 4 | 4414 | 1 | 64 | 0 |
| 523670 | 5 | 13911 | 1 | 128 | 4 |

负数经 ReLU 后均可能变成 0，因此只检查最后一个字节会漏掉某些错误。波形中的 product 只反映第 0 路，检查第 2 路时应使用 lane=2 的 sum。
