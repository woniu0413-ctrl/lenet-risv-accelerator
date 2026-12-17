from pathlib import Path
import csv,html
E=Path('sim/conv_audit/evidence')
def rows(file):
 return list(csv.DictReader((E/(file+'.csv')).open()))
pages=[]
def page(title,sub):
 pages.append(f'<h1>{title}</h1><div class="lead">{sub}</div>')
def add(t):pages[-1]+=t
def h(t):add('<h2>'+t+'</h2>')
def p(t):add('<p>'+t+'</p>')
def note(t):add('<aside>'+t+'</aside>')
def pre(t):add('<pre>'+html.escape(t)+'</pre>')
def tbl(header,body):
 add('<table>'+''.join('<tr>'+''.join(f'<{tag}>{v}</{tag}>' for v in line)+'</tr>' for tag,line in [('th',header.split('|'))]+[('td',line.split('|') if isinstance(line,str) else line) for line in body])+'</table>')
def wave(f,start,keys):
 a=[r for r in rows(f+'_trace') if int(r['ns'])>=start][:8]
 assert 7<=len(a)<=8
 n=32+32*len(keys)
 g=[f'<svg width="100%" viewBox="0 0 804 {n}" xmlns="http://www.w3.org/2000/svg" style="font:15px Consolas,monospace">']
 def tx(x,y,v,color='#163451'):g.append(f'<text text-anchor="middle" fill="{color}" x="{x}" y="{y}">{v}</text>')
 for i,r in enumerate(a):
  x=110+86*i
  col='#c7ede4' if r['ns'] in ('489050','523610','523670','699750','31550') else ('#edf4f9' if i%2==0 else '#f7fafc')
  g.append(f'<rect x="{x}" width="85" height="{n}" fill="{col}"/>')
  tx(x+43,21,r['ns'])
 tx(53,21,'ns')
 for j,k in enumerate(keys):
  y=51+j*32
  tx(53,y,k)
  prev=None
  for i,r in enumerate(a):
   x=110+86*i
   if k in ('start','busy','wr_en','done'):
    z=y+3-int(r[k])*17
    g.append(f'<path d="M{x} {prev or z} V{z} h86" fill="none" stroke="#007769" stroke-width="2.6"/>')
    prev=z
   else:tx(x+43,y,'—' if k in ('data','wr_addr') and r['wr_en']=='0' else r[k])
 add(''.join(g)+'</svg>')
page('LeNet 卷积硬件设计与验证','E203 RISC-V 处理器 · INT8 卷积加速器 · RTL 仿真实验报告')
p('实验针对 LeNet 的两层卷积，验证三件事：乘加结果是否与 PyTorch 一致，硬件是否在正确的时钟沿写入正确地址，以及计入数据传输后能否达到 RISC-V C 实现的 10 倍速度。')
add('<div class="metric"><div><b>448,000</b>INT32 卷积结果逐点一致</div><div><b>40.51 ×</b>Conv1 独立测速</div><div><b>132.74 ×</b>Conv2 独立测速</div></div>')
h('验收结果与适用范围')
tbl('作业要求|取证方法|本次结论',[
'卷积与 Conv2d 等效|100 张 MNIST，按层独立输入|两层全部通过',
'验证关键 IP 波形|两种模式各 10 张，逐沿检查|各 20 组通过',
'卷积加速至少 10 倍|10 张，E203 mcycle，含传输|两层最低值均达标',
'测试异常输入|16 组定向与随机输入，两层独立|32 组层测试通过',
'推理与串口输出|10 张，七层连续运行并解码 TX|10/10 与标签一致',
'板上部署和计时|高云综合、时序、下载及串口实测|待完成'])
note('结论限于 RTL 仿真。独立测速使用专用 32 位读回配置。默认整网保留 8 位激活输出。两项加速比均为单层数据，不能当作整网加速比。')
h('阅读路径')
p('第 2–3 页介绍计算模型、硬件结构和 ICB 接口。第 4 页说明数值验证。第 5–6 页对照真实 VCD 解释时序。第 7 页给出测速边界和结果。第 8 页核对整网及其他模块。第 9 页列出复现步骤、证据和上板清单。')
p('实验基线为个人开发分支 83b10d1，加本报告随附的卷积验证改动。目标板为 Tang Mega 138K，工程按 31002、Device B、50 MHz 配置，实物版本待核实。')
h('验证数据索引')
p('数值表 numeric.csv、stress.csv　/　时序表 waves.csv、raw_waves.csv<br>计时表 raw.csv、fused.csv　/　分类结果 full.csv。各表均位于 sim/conv_audit/evidence 目录。')
page('01　卷积的计算边界','输入是整数特征图，核心输出是包含偏置的有符号 32 位累加值。')
h('从训练参数到硬件输入')
p('PyTorch 训练得到浮点权重与偏置，量化过程导出有符号 8 位输入和权重、32 位偏置及各通道的缩放参数。输入按通道、行、列存放，权重按输出通道、输入通道、核行、核列存放。每个输出通道对应一组滤波器和一个偏置。')
tbl('层|输入 C×H×W|输出 C×H×W|每点乘积|乘加总数',[
'Conv1|1×28×28|6×24×24|25|86,400','Conv2|6×12×12|16×8×8|150|153,600'])
p('两层均采用 5×5 核，步长 1，无填充，不翻转卷积核。输出坐标为 (o,y,x)，输入通道为 i，核行列为 u、v。每个输出点仅加一次偏置。')
pre('A[o,y,x] = b[o] + Σᵢ Σᵤ Σᵥ X[i,y+u,x+v] × W[o,i,u,v]\n0 ≤ i < C     0 ≤ u,v < 5     0 ≤ y < H−4     0 ≤ x < W−4')
h('用第 3 张输出图的左上角核对地址')
p('样本 0000 的 Conv2 输入为 6 张 12×12 的标准池化结果。第 3 张输出图对应 o=2，左上角对应 y=x=0。偏置 b[2] 为 1812，权重起点为 2×150=300。')
tbl('乘积序号|输入下标|权重下标|操作|小计',[
'1|0|300|1812 + 3 × (−13)|1773','2|1|301|1773 + 3 × 33|1872','5|4|304|1779 + 3 × (−58)|1605','6|12|305|1605 + 3 × 7|1626','26|144|325|换输入通道，继续累加|保留前 25 项','150|772|449|累加最后一个乘积|4070'])
note('输入行跨度为 12，权重行跨度为 5，所以第 6 项分别访问 12 和 305。结果地址为 2×8×8=128。此处 4070 是卷积参考值，后处理得到的 4 另行检查。')
h('位宽与舍入')
p('INT8 乘积用有符号 16 位保存。最坏部分和不超过 |偏置| + 150×16,384，导出参数已检查不超 INT32。默认模式用 64 位乘积缩放，取绝对值、加半、右移、恢复符号，再限幅并执行 ReLU。移位为零时跳过舍入。')
page('02　硬件架构与控制','共享一个输入读端口，同时更新 6 路或 16 路输出通道。')
pre('E203  ── ICB ──▶ lenet_icb_reg ──▶ ops ──▶ conv\n                                              │\n特征 RAM ── 每拍一个输入 ──▶ 并行乘加阵列 ◀── 本地权重缓存 ◀── ROM\n                               │\n                 每通道一个 INT32 累加器\n                     ├─ 默认模式 → 三级激活流水线 → 另一组特征 RAM\n                     └─ 独立模式 → 32 位结果 RAM → ICB 读回')
p('先从单端口 ROM 装载各通道权重、偏置与缩放参数。窗口内各路同时需要相同的输入字节，广播一次即可。各路使用独立权重和累加器。权重跨位置复用，结果逐通道发送，减少并行写端口需求。')
h('状态机与同步读取')
tbl('状态|行为|结束条件',[
'0 · IDLE|等待启动，初始化位置与计数器|接受 start',
'1 · LOAD|每拍请求一项参数|发出第 150 或 2400 项',
'2 · FLUSH|接收同步 ROM 的最后一项|1 拍后进入 READ',
'3 · READ|读取输入，累加上拍返回的乘积|发出第 25 或 150 项',
'4 · LAST|补入最后一项乘积|所有有效通道累加完毕',
'5 · SEND|按 lane 送出累加值|独立模式末路直接完成写入',
'6 · DRAIN|默认模式等待激活流水线排空|转下一位置或发出 done'])
p('tap 表示窗口内乘积序号。令 i=⌊tap/25⌋，u=⌊(tap mod 25)/5⌋，v=tap mod 5。读地址为 iHW+(y+u)W+x+v。读请求延迟一拍返回，delayed_tap=0 时用偏置初始化。写地址为通道号×单图面积+位置，Conv1 最大地址 3455，需要 12 位。')
h('ICB 控制顺序')
p('基址 0x10014000。CONTROL(+00) 写 2 清状态，BANK(+10) 选源区，DATA_ADDR(+14) 置零，DATA_WRITE(+18) 连续写入。OP(+0C) 选 5 或 6，CONTROL 写 1 启动。轮询 STATUS(+08)，错误或超时即失败。完成后读 CYCLES(+20)，切换存储区，从 DATA_READ(+1C) 顺序读出。偏移均为十六进制。')
note('LENET_RAW_BENCH 仅用于卷积专用镜像。结果 RAM 为 3456×32 位，即 13.5 KiB。整网模式关闭该宏，由原有特征存储器传递 INT8 数据。')
page('03　独立数值验证','把标准输入直接送到待测层，隔离上游误差，同时保留激活前与写回后的两套证据。')
tbl('被测层|独立输入|INT32 参考|INT8 参考',[
'Conv1|input.mem|conv1_acc.mem|relu1.mem','Conv2|pool1.mem|conv2_acc.mem|relu2.mem'])
h('参考数据与判定方法')
p('固定选取 MNIST 测试集索引 0–99。像素按 ⌊(像素×127+127)/255⌋ 转换。Python 整数循环生成参考，前 10 张与原仓库文件逐项比对。PyTorch 将同一批整数数据转为双精度，用 F.conv2d 独立计算，再比较所有结果。第二层直接使用标准 Pool1，避免把池化误差带入卷积。')
p('Icarus 测试台在 SEND 状态按 lane×area+pos 读出 sum。每次 wr_en 有效时，以 wr_addr 索引参考字节，检查有无未知值、重复地址、越界和错误数据。结束时核对数量与周期。任一项不符即失败。')
tbl('100 张输入|累加值比较|激活输出比较|数值差异',[
'Conv1|345,600|345,600|0','Conv2|102,400|102,400|0','合计|448,000|448,000|0'])
note('负的错误结果可能被 ReLU 统一变成零。核对激活前的 INT32 数值能发现这类错误。上述一致性针对量化操作数，不代表与浮点训练模型逐位相同。')
h('额外的定向输入与压力测试')
tbl('测试组|组数|主要覆盖风险',[
'全 0、全 −128、全 127|3|偏置、符号扩展和累加范围',
'按列交替、棋盘格|2|行跨度、正负抵消和通道顺序',
'左上、右下、中心单点脉冲|3|边界、窗口方向和末通道寻址',
'通道梯度、固定种子随机输入|8|跨通道累加、数据相关错误'])
p('两层各注入 16 组独立输入，保留训练得到的权重和偏置。共 32 组层测试，71,680 个位置的累加和写回均通过。该测试不覆盖任意权重、任意时钟或所有总线异常。')
page('04　纯卷积时序与写回','样本 0000 · 独立 INT32 模式 · 下图由 VCD 上升沿前的信号值重绘，每列 20 ns。')
h('A　Conv1 接受启动')
wave('raw',31510,['start','busy','state'])
p('31550 ns 采到 start，下一列 busy 有效，状态由 IDLE 进入 LOAD。busy 期间禁止下一层抢占。标色列为观察点。')
h('B　Conv2 第一组输出')
wave('raw',488970,['state','lane','wr_en','wr_addr','data'])
p('488990 ns 处于 LAST。进入 SEND 后，连续逐拍输出各通道的卷积和。489050 ns 写地址 128，数据为 4070。每个通道占 64 个位置，所以地址按 64 递增。')
h('C　Conv2 最后一次写回')
wave('raw',699630,['busy','wr_en','wr_addr','done'])
p('699730 ns 写入地址 1023，下一上升沿采到 done。此时已覆盖 16×64 个不同地址。写使能为低时忽略数据总线。')
note('两层的独立 IP 忙周期为 18,583 和 13,089。对照 raw_waves.csv，启动至采到完成的时间差等于（忙周期 + 1）× 20 ns。')
page('05　怎样核对三级激活延迟','样本 0000 · 默认 INT8 输出模式 · 同一输出位置送入激活和写回 RAM 的时刻相隔三拍。')
wave('fused',523550,['state','lane','sum','wr_en','wr_addr','data'])
p('上图取自默认模式的 Conv2 波形。523610 ns 时，lane=2、pos=0，激活输入 sum=4070。523670 ns 时，wr_en=1、wr_addr=128、wr_data=4。此时 lane 已经变为 5，当前 sum 属于另一个通道。')
pre('输出地址 = 2 × 64 + 0 = 128\n缩放结果 = (4070 × 0x40BFB298 + 2³⁹) >> 40 = 4\n写回延迟 = 523670 − 523610 = 60 ns = 3 拍')
h('周期数与数据流交叉检查')
p('设 K 为每点乘积数，O 为输出通道数，P 为单张输出图面积。每层先用 K×O 拍装载权重，再用 1 拍收尾。每个位置需要 K 拍 READ、1 拍 LAST 和 O 拍 SEND。默认模式还要等 3 拍流水线排空。')
tbl('层|独立卷积忙周期|默认模式忙周期|额外周期',[
'Conv1|151 + 576×32 = 18,583|151 + 576×35 = 20,311|1,728',
'Conv2|2,401 + 64×167 = 13,089|2,401 + 64×170 = 13,281|192'])
h('波形通过条件')
p('每种模式均为 10 个独立 VCD。检查 op 和存储区、地址范围与唯一性、逐项数值、busy 拍数、完成时刻。独立模式核对有符号 32 位写回，默认模式还要核对激活前的 sum 和激活后的 INT8 字节。两种模式均通过。')
note('图中只展示选定时间窗。完整数据见 raw_trace.csv、fused_trace.csv 与逐样本统计表。两种配置的启动时间不同，应按通道与空间位置配对。')
page('06　E203 软硬件性能对比','10 张输入各自构建固件。主指标为同一层 C 计算周期除以硬件含传输周期。')
h('统一计时基准')
p('E203 使用 csrr 读取 mcycle，取 32 位无符号差值。输入已在片上，硬件部分包含清状态、复制输入、配置、启动与轮询、结果读回。逐项比较及 UART 打印放在计时之外。C 固件使用 -O2。仿真在电脑上耗费的时间不参与计算。')
p('独立模式的 C 基线按通道执行 INT32 卷积。DTCM 为 16 KiB，参考和回读各用 576 个字的缓冲区。逐通道累加读回和软件计时区间，计入分段读取计数器的成本。每次硬件启动计算整层，操作数和结果均与参考核对。')
tbl('独立卷积|C 周期|IP 忙周期|启动至返回|含传输周期|加速比',[
'Conv1|2,305,830|18,583|18,651|56,915|40.51 ×',
'Conv2|4,024,336|13,089|13,162|30,318|132.74 ×',
'两层合计|6,330,166|31,672|31,813|87,233|72.57 ×'])
p('10 份镜像的摘要不同，固定循环下各层周期相同。按 50 MHz 换算，Conv1 为 46.1166 ms 对 1.1383 ms，Conv2 为 80.4867 ms 对 0.6064 ms。两层均逐张超过 10 倍。只拿 IP 忙周期作为分母会高估加速。')
h('补充对照：含激活的单层测速')
p('原固件分别输入标准图像与标准 Pool1，执行卷积、偏置、重新量化和 ReLU，写回 INT8。C 使用原有 64 位累加实现。测量不含池化、全连接或分类。')
tbl('层|C 平均周期|硬件含传输|最低倍数|总周期比|最高倍数',[
'Conv1|2,947,623.4|58,557|50.3281|50.3377|50.3463',
'Conv2|4,780,451.1|30,349|157.5059|157.5159|157.5312'])
note('两层独立计时之和的比值为 86.92 倍。两组的 C 累加位宽、后处理、输出宽度和读回策略均有差异，不能用两组耗时相减来证明 ReLU 的加速比。')
h('数据出处')
p('独立卷积读回端口在本次修改后重新运行，raw.csv 与此前逐项一致。含激活对照引用同一组样本的既有 fused.csv。两表保存样本编号、固件 SHA-256、读回数量和四项计数。')
page('07　整网检查与团队验收缺口','10 张图用于检查系统连接。分类准确率、卷积逐点一致性和单层加速比分开评价。')
h('从 784 个输入到 10 个有符号分数')
p('E203 依次写入操作号 5、0、6、1、2、3、4。每层完成后交换两组特征 RAM。Pool2 的 16×4×4 个数按通道连续存放，FC1 顺序读取，展平无需搬运。FC3 保留有符号分数，处理器取最大值的下标并经串口发送。')
add(Path('docs/conv_evidence/network-timing.svg').read_text().replace('width="1080" height="505" font-family','width="100%" style="max-height:245px" font-family'))
p('图据样本 0000 的完整系统 VCD。10 张整网仿真另由 Verilator 监视写回并解码串口，共 58,140 次写回通过，UART 结果依次为 7、2、1、0、4、1、4、9、5、9。仅覆盖七类，不能据此宣称整网硬件准确率达到 95%。')
h('对照团队基线 82bee24 后的建议')
tbl('对象|已有证据|还需补充',[
'全连接 ≥10×|10 张，FC1、FC2 和 FC3 输出|分离激活前累加、逐层 C 与硬件计时',
'池化 ≥5×|10 张，两层标准输入与输出|负数、并列最大值、末窗口和软硬件计时',
'ReLU 等 ≥5×|激活与卷积、全连接联合验证|单独验证负数、零、饱和边界并建立 C 基线',
'一幅图的时间|样本 0000 的层级时序|从下载完成到分类结束的统一计时',
'串口与板测|内嵌样本，已解码仿真 TX|实现电脑下发图像并在实板保存收发记录'])
p('团队 tb_lenet_ops.sv 检查 10 张 × 5 层共 13,340 个输出。check_layers.svh 以样本 0000 验证单独 FC3 和 Pool2 到 FC3 的链路。现有忙周期只能证明硬件计数，尚缺上述各项同口径软件分母与硬件结果。')
page('08　复现步骤、资料与交付边界','从项目根目录运行。保留脚本打印的构建路径，便于核对源数据、镜像和波形。')
h('复现本次卷积实验')
p('环境为 WSL、Icarus Verilog、Verilator 4.038、xPack RISC-V GCC 13.3、Python 3 和 PyTorch 2.11.0+cpu。依赖位置和解释器设置见 sim/conv_audit/README.md。')
pre('python3 sim/conv_audit/numeric.py\npython3 sim/conv_audit/torch_check.py <上一步打印的目录>\npython3 sim/conv_audit/numeric.py --stress\npython3 sim/conv_audit/waves.py\npython3 sim/conv_audit/waves.py --raw\npython3 sim/conv_audit/run.py raw fused full')
p('前两项核对 100 张数据，第三项运行 16 组压力输入，随后生成两套波形。最后一项分别运行独立卷积、含激活单层和整网。每项保留控制台输出，检查 CSV 是否完整。用 GTKWave 打开样本目录中的 conv.vcd，按第 5、6 页信号名定位。')
h('高云与实板待办')
p('① 核对板卡、GW5AST-138B 器件、CST 和 20 ns 时钟约束。独立测速配置需同时使用 LENET_RAW_BENCH 和对应 raw 固件，整网配置关闭该宏并重建 full 镜像。不得混用。')
p('② 分别综合与布局布线，记录 LUT、寄存器、DSP、RAM 和最差时序裕量。检查 ROM 相对路径及 ram.hex 摘要。确认下载文件与工程一致，串口设 115200、8N1。')
p('③ 上板后另测从图片下载完成到识别结束的周期。拓展项建议记录 100 张总耗时、单张最大值与平均值，并用更大样本核对分类准确率。尚无实板数据。')
h('参考资料与复核记录')
p('[1] 蒋磊，课程任务书《为 RISC-V 微控制器 SoC 设计用于 LeNet 手写检测算法的硬件加速器》，2026-10-07 版，第 2–3 页。<br>[2] LeCun 等，Gradient-Based Learning Applied to Document Recognition，Proceedings of the IEEE，86(11)，1998，2278–2324。<br>[3] 项目 rtl/ip/{conv,ops,lenet_icb_reg,activation}.v、tb/tb_conv_icb.sv、firmware/lenet/src/bench.h、sim/conv_audit/evidence/ 及 docs/conv_evidence/。')
note('本报告为 AI 辅助复核稿，含自动生成的测试代码、仿真记录及分析。须按课程要求独立复现、审查设计、登记提示词和验收过程，并补充本人分析与真实板测记录。')
style="""@page{size:A4;margin:0}*{box-sizing:border-box}body{margin:0;color:#203950;background:#e7edf1;font:10.6pt/1.62 "Microsoft YaHei",sans-serif}section{margin:0 auto;width:210mm;height:296.7mm;position:relative;background:white;padding:14mm 16mm 16mm;break-after:page}section:last-child{break-after:auto}header,footer{display:flex;justify-content:space-between;align-items:center;font:bold 9pt Arial;color:#007769;letter-spacing:1.3px;border-bottom:2px solid #087c70;padding-bottom:9px}footer{position:absolute;bottom:10mm;left:16mm;right:16mm;border-bottom:0;border-top:1px solid #c0d0db;padding:8px 0 0;color:#526d80}h1{font-size:22pt;line-height:1.24;margin:22px 0 10px;color:#163451}h2{margin:19px 0 7px;color:#006d65;font-size:13pt;line-height:1.4}.lead{font-size:11pt;color:#4b6478;margin-bottom:15px}p{margin:9px 0;text-align:justify}table{width:100%;border-collapse:collapse;font:10pt/1.5 "Microsoft YaHei";margin:12px 0}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid #dce5ed}th{background:#183752;color:white;white-space:nowrap}tr:nth-child(odd){background:#f0f5f8}tr td:first-child{font-weight:bold;color:#173954}aside{border-left:4px solid #00796e;background:#e8f6f3;padding:11px 15px;margin:14px 0;font-size:10pt}pre{background:#f0f5fa;padding:13px;font:10pt/1.55 Consolas,"Microsoft YaHei";white-space:pre-wrap}.metric{display:flex;justify-content:space-between;background:#163451;color:white;padding:16px;margin:18px 0;font-size:9pt}.metric b{display:block;font: bold 23pt Arial;color:#83e6cc;margin-bottom:5px}svg{display:block;margin:10px auto}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}section:nth-child(2) td,section:nth-child(3) td{padding:4px 8px}section:nth-child(2) h2,section:nth-child(3) h2{margin:13px 0 6px}section:nth-child(2) pre{margin:8px auto} @media screen{section{margin:15px auto}}"""
out='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>LeNet 卷积硬件设计与验证</title><style>'+style+'</style><body>'
for i,body in enumerate(pages,1):
 out+=f'<section><header><span>LENET　 /　 CONVOLUTION</span><span>E203　 ·　 RTL　 /　 2026.12.17</span></header>'+body+f'<footer><span>FPGA　 /　 TANG MEGA 138K</span><span>{i:02}　 /　 09</span></footer></section>'
out=out.replace('软件分母与硬件结果','软件基线与硬件结果')
Path('docs/conv_report/LeNet-convolution.html').write_text(out+'</body></html>')
