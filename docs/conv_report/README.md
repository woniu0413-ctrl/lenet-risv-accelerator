# LeNet 卷积设计与验证

[阅读报告](LeNet-convolution.pdf) · [运行实验](../../sim/conv_audit/README.md) · [逐样本结果](../../sim/conv_audit/evidence/README.md)

独立模式在编译时定义 `LENET_RAW_BENCH` 并使用匹配的固件，结果经 32 位接口读回。默认整网模式不要定义该宏。两种配置均未进行高云综合或实板验证。

## 波形与原始日志

附样本 0000 的完整时间范围。由仓库根目录执行下列命令，每个 GTKWave 窗口关闭后继续下一条。其余样本的大体积 VCD 通过 waves.py 生成。

```bash
mkdir -p build
gzip -dc docs/conv_report/conv-raw.vcd.gz > build/report-raw.vcd
gzip -dc docs/conv_report/conv-fused.vcd.gz > build/report-fused.vcd
gzip -dc docs/conv_report/network.vcd.gz > build/report-full.vcd
python3 tools/check_conv_wave.py --full build/report-full.vcd
gtkwave build/report-raw.vcd docs/conv_report/raw.gtkw
gtkwave build/report-fused.vcd sim/conv.gtkw
gtkwave build/report-full.vcd
```

在独立模式下定位 489050 ns 查看第三通道的 4070。默认模式下定位 523610 ns 和 523670 ns，分别查看 sum 和写回的 4。整网波形来自先前的 E203 整网 Icarus 仿真。两种 IP 波形来自当前版本。逐样本串口文本和地址级写回记录压缩在 [audit-logs.zip](audit-logs.zip)，包含独立模式、含激活单层、整网三组各 10 张。

## 排版与版本

仓库根目录运行 `python3 docs/conv_report/render.py` 生成自包含的 HTML。用浏览器打开，按 A4、边距无、打印背景、关闭浏览器页眉页脚导出 PDF。实验表格与结论是本次复核记录，重做实验时须同步核对正文数字。页面用到的原始采样行见两个 trace.csv。

本报告为 AI 辅助设计复核，课程要求个人独立完成主要分析、设计与验证。需另存提示词、工具使用、个人验收、排错和板测记录。
