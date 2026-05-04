---
name: sch2rtl-check
description: FPGA全流程开发技能——覆盖Altium原理图解析、Verilog代码理解与审查、硬件-软件信号匹配验证、仿真testbench生成与波形分析、协议解析、状态机审查、约束文件生成。支持三模冗余(TMR)设计、SPI/UART/1-Wire接口、ADC通道映射。触发词(中文)：检查原理图、原理图和代码匹配、检查管脚映射、审查Verilog、审查代码、生成testbench、生成仿真、分析波形、检查协议、审查状态机、检查时序、跑仿真、运行仿真、代码理解、信号比对、约束文件、XDC生成、FPGA开发、硬件匹配、管脚分配、端口检查。触发词(English): check schematic vs code, verify pin mapping, understand this verilog, review FPGA code, generate testbench, analyze waveform, check protocol, review state machine, check timing, run simulation, signal comparison, constraint file, XDC generation, FPGA development, hardware matching, pin assignment, port check.
---

# FPGA全流程开发技能 (sch2rtl-check)

## 目标

从原理图到仿真验证的完整FPGA开发流程辅助，涵盖以下能力域：

1. **原理图解析** — 解析Altium SchDoc，提取信号/管脚/器件
2. **代码理解** — 分析Verilog模块架构、信号流、状态机
3. **硬件-软件匹配** — 原理图信号 vs RTL端口比对
4. **仿真验证** — testbench生成、波形分析、协议验证
5. **设计模式积累** — 记录并复用已验证的设计模式

## 关联Skills与集成

| Skill | 用途 | 集成方式 |
|-------|------|---------|
| `verilog` | 编码风格与综合兼容性 | 代码审查时引用其规范 |
| `chipforge` | iverilog编译+VCD波形分析+知识图谱 | 仿真验证时调用其工具链 |
| `kicad` | KiCad项目分析+信号检测器 | KiCad项目时转交 |
| `spice` | 模拟子电路仿真(滤波器/分压器等) | 检测到模拟电路时转交 |

### 协作规则
- 遇到 `.kicad_sch` / `.kicad_pcb` 文件 → 转交 `kicad` skill
- 需要 iverilog 编译仿真 → 使用 `chipforge` skill 的工具路径
- 需要 SPICE 仿真(RC/LC/opamp) → 转交 `spice` skill
- Verilog 编码风格问题 → 参考 `verilog` skill 规范

---

## 一、原理图解析

### 1.1 Altium SchDoc解析

SchDoc是OLE2二进制格式，用olefile提取信号名：

```bash
# 使用快捷方式
parse-schdoc <原理图目录> --group --output signals.json

# 或直接调用Python脚本
python <skill-path>/scripts/parse_schdoc.py <原理图目录> --group --output signals.json
```

参数：
- `--filter <prefix>` : 只提取特定前缀的信号（如 `SOC0_`）
- `--module <name>` : 只解析包含特定模块名的文件
- `--group` : 按类别分组输出
- `--format json|csv|txt`

手动解析方法见 `references/altium-signal-extraction.md`

### 1.2 信号命名映射表（持续积累）

| 类别 | Altium命名 | Verilog命名 | 说明 |
|------|-----------|------------|------|
| FPGA前缀 | `SOC0_CON_F_B2_0` | `CON_B2_0` | "F"=FPGA侧 |
| 低有效 | `CS0#` | `CS_N` / `CS0` | Altium用#，Verilog用_N |
| 火工输出 | `S0_OC0_ZHD_0` | `CON_ZHD_0` | OCn_=输出通道编号 |
| ADC SPI | `SOC0_ADC_CLK` | `LSX_ACQ_CLK` | 不同命名传统 |
| AD7616 | `S0_AD0SPI_SCLK_F` | `ADSPI_SCLK` | _F=隔离后FPGA侧 |
| 采集 | `SOC0_B1_ACQ` | `ACQ_B1` | 词序交换 |
| RS422 | `SOC0_IHSRS422_D4` | `rs422_tx` | 收发器管脚 vs 功能 |
| DS18B20 | `SOC0_DS18B20_CHn` | `DS18B20[n]` | 通道号→向量索引 |

### 1.3 三模冗余(TMR)设计识别

Altium中信号重复三次：`SOC0_*`, `SOC1_*`, `SOC2_*`  
RTL只有一套程序（三片FPGA装载相同bit文件）  
比对时取SOC0_为基准，忽略SOC1_/SOC2_

---

## 二、Verilog代码理解

### 2.1 端口提取

```bash
# 使用快捷方式
parse-verilog-ports <verilog目录> --top sx_top --recursive --format txt

# 或直接调用Python脚本
python <skill-path>/scripts/parse_verilog_ports.py <verilog目录> --top sx_top --recursive --format txt
```

### 2.2 代码审查要点

阅读Verilog代码时，按以下维度分析：

#### 模块层次结构
```
顶层模块 (sx_top.v)
├── uart_rx          — 串口接收（串行→字节流）
├── proto_rx_fsm     — 协议接收状态机（帧解析+三模校验）
├── pd_driver × 2    — 配电驱动（_0和_1双路独立判断）
├── ad7616_acq       — 16通道ADC采集
├── ads1118_acq      — 双CS ADS1118采集
├── ds18b20_acq      — 4路温度传感器
├── proto_tx         — 协议发送帧构建
└── uart_tx          — 串口发送（字节流→串行）
```

#### 关键设计模式

**1. 输入信号同步（跨时钟域）**
```verilog
reg sig_s1, sig_s2;
always @(posedge clk) begin
    sig_s1 <= external_signal;
    sig_s2 <= sig_s1;  // 使用sig_s2
end
```

**2. 双路独立三模判断**
```verilog
// 两个pd_driver实例各自独立判断三模一致性
// _0路和_1路分别判断，各自执行
pd_driver u_pd_driver_0 (...);  // 控制 CON_*_0 输出
pd_driver u_pd_driver_1 (...);  // 控制 CON_*_1 输出
```

**3. 控制编码（2bit对编码）**
```
2'b10 = 导通(ON)    → set output high
2'b01 = 关断(OFF)   → set output low
2'b00 = 不变        → keep current state
2'b11 = 错误        → invalid, reject command
```

**4. 板卡选择验证**
```verilog
wire board_ok = (board_sel[7:4] == 4'b1111) && (board_sel[3:0] == SEL);
```

**5. 发送触发逻辑**
```verilog
// AD7616 + ADS1118 都完成 OR 超时1ms → 触发发送
if ((ads_done && ad7616_done) || acq_timeout)
    tx_trigger <= 1;
```

#### 状态机审查清单

- [ ] 所有状态可达
- [ ] 所有状态有出口（无死锁）
- [ ] 默认/异常状态处理（default分支）
- [ ] 复位后初始状态正确
- [ ] 状态编码合理（one-hot / binary / gray）
- [ ] 输出信号在所有状态都有定义（无锁存器）

### 2.3 Verilog编码规范（集成自verilog skill）

#### 命名规范
- 低有效信号: `_n` 后缀（`rst_n`, `cs_n`）
- 时钟: `clk` 或 `clk_<domain>`
- 每个文件一个模块，文件名=模块名
- 实例化必须用命名端口连接（禁止位置连接）

#### always块规范
```verilog
// always_ff: 只做简单赋值，不含逻辑
always_ff @(posedge clk) begin
    count <= count_next;
    state <= state_next;
end

// always_comb: 所有组合逻辑放这里
always_comb begin
    count_next = count + 8'd1;
    state_next = enable ? RUNNING : IDLE;
end
```

#### 防锁存器
```verilog
always_comb begin
    data_next = data_reg;   // 默认赋值在前
    valid_next = 1'b0;
    case (state)
        IDLE: data_next = 8'd0;
        LOAD: data_next = data_in;
        default: data_next = data_reg;
    endcase
end
```

#### FSM标准模式（enum状态编码）
```verilog
typedef enum logic [1:0] { IDLE, RUN, DONE } state_t;
state_t state, state_next;

always_comb begin
    state_next = state;
    case (state)
        IDLE:    if (start)  state_next = RUN;
        RUN:     if (finish) state_next = DONE;
        DONE:    state_next = IDLE;
        default: state_next = IDLE;
    endcase
end

always_ff @(posedge clk) begin
    state <= rst_n ? state_next : IDLE;
end
```

#### 跨时钟域(CDC)
```verilog
// 单bit: 2级同步器
reg [1:0] sync_reg;
always @(posedge clk_dst) sync_reg <= {sync_reg[0], signal_src};
wire signal_sync = sync_reg[1];

// 多bit: Gray码转换
function [W-1:0] bin2gray(input [W-1:0] bin);
    bin2gray = bin ^ (bin >> 1);
endfunction
```

#### Yosys综合兼容性
| 避免 | 使用 |
|------|------|
| `return expr;` | `function_name = expr;` |
| `interface`/`modport` | 显式端口列表 |
| `unique case` | `case` + `default` |
| 多维packed数组端口 | 展平为单向量 |

#### SVA断言（验证用）
```verilog
// 即时断言
assert (count < MAX) else $error("overflow");

// 并发断言
property p_handshake;
    @(posedge clk) disable iff (!rst_n)
    valid |-> ##[1:3] ready;
endproperty
assert property (p_handshake);
```

### 2.3 协议帧格式

#### 接收帧（主控→配电，32字节）
```
[0:3]   帧头      0x5A 0xA5 0x5A 0xA5
[4:5]   帧头标识   0x7E 0x81
[6:7]   帧长度    0x00 0x20 (32)
[8:9]   时间戳    不判断只接收
[10]    板选1     高4位=1111, 低4位=SEL[3:0]
[11]    控制类型1  0x11=仪器配电, 0x12=火工配电
[12:15] 控制指令1  按2bit对编码
[16:21] 第二组(必须与第一组一致)
[22:27] 第三组(必须与前两组一致)
[28:29] CRC-16-IBM 覆盖[0:27]
[30:31] 帧尾      0xAA 0x55
```

#### 发送帧（配电→主控，68字节）
```
[0:1]   帧头      0x5A 0xA5
[2:3]   帧长度    0x00 0x44 (68)
[4:7]   状态寄存器  32bit
[8:15]  DS18B20温度 4组×2字节
[16:47] AD7616采集  16通道×2字节
[48:55] ADS1118 CS0 4通道×2字节
[56:63] ADS1118 CS1 4通道×2字节
[64:65] CRC-16-IBM 覆盖[0:63]
[66:67] 帧尾      0xAA 0x55
```

#### UART帧格式
```
500Kbps, 100MHz系统时钟
1起始 + 8数据 + 1奇校验 + 2停止 = 12bits/字节
```

### 2.4 状态寄存器定义（32bit）

```
Bit31:    初始状态（10ms内有/无控制输入）
Bit30:    帧头错误
Bit29:    帧头标识错误
Bit28:    帧尾错误
Bit27:    帧长异常（帧头/帧尾/帧长任一错误）
Bit26:    CRC错误
Bit25:    三模板选不一致
Bit24:    三模控制类型不一致
Bit23:    三模控制指令不一致
Bit22:    板卡选择不匹配（高4位≠1111 或 低4位≠SEL）
Bit21:    控制类型无效（非0x11/0x12）
Bit20:    控制指令无效
Bit19-18: 保留(0)
Bit17:    采集超时（1ms）
Bit16:    时间戳超差（>10）
Bit15-10: 保留(0)
Bit9:     ACQ_FPD（电磁阀配电IO采集）
Bit8:     ACQ_HPD（火工配电IO采集）
Bit7:     ACQ_ZHD（火工转电IO采集）
Bit6:     ACQ_ZD（仪器转电IO采集）
Bit5:     ACQ_B6
Bit4:     ACQ_B5
Bit3:     ACQ_B4
Bit2:     ACQ_B3
Bit1:     ACQ_B2
Bit0:     ACQ_B1
```

---

## 三、硬件-软件匹配

### 3.1 自动化比对

```bash
# 使用快捷方式（推荐一键命令）
sch2rtl-check <原理图目录> <Verilog目录> --sch-filter "SOC0_" --xdc --output report.md

# 或使用 compare-signals 快捷方式
compare-signals --sch-dir <原理图目录> --rtl-dir <Verilog目录> \
  --sch-filter "SOC0_" --xdc --output report.md

# 或直接调用Python脚本
python <skill-path>/scripts/compare_signals.py \
  --sch-dir <原理图目录> --rtl-dir <Verilog目录> \
  --sch-filter "SOC0_" --xdc --output report.md
```

### 3.2 信号分类

| 类别 | 原理图信号模式 | RTL端口模式 |
|------|-------------|-----------|
| 时钟复位 | CLK, RST, POR, BOOT | clk, rst_n, ZK_CLK |
| 板选 | SEL, VSEL | SEL[3:0] |
| 串行通信 | IHSRS422, UART, I1553B | rs422_rx/tx |
| 控制输出 | CON_*, CON_F_*, OC*_ | CON_*_{0,1} |
| IO采集 | *_ACQ | ACQ_* |
| SPI/ADC | AD0SPI_*, ADC_* | ADSPI_*, LSX_ACQ_* |
| 温度传感 | DS18B20_CH* | DS18B20[*] |
| 调试 | JTAG_*, ITC* | (通常PS侧或不需PL实现) |
| DDR内存 | PSDDR_* | (PS侧，不需PL实现) |

### 3.3 Zynq PS/PL边界判断

以下信号由PS(处理系统)处理，**不需要PL(可编程逻辑)实现**：
- DDR3内存: `PSDDR_*`（MIG IP自动处理）
- QSPI Flash: `QSPI0_*`, `QSPI1_*`
- JTAG: `JTAG_*`（调试端口）
- MIO: `SOCA_MIO*`
- Boot: `BOOT_*`
- PS复位: `PS_POR_B`, `PS_SRST_B`

以下信号**可能需要PL实现**，需确认：
- I1553B: `I1553B_*`（军用总线，视需求）
- ITC: `ITCCLK_*`, `ITCRST_*`（同步时钟）
- UART备份: `UART*_SEC`（冗余路径）

---

## 四、仿真验证

### 4.1 Testbench生成模式

#### 基本testbench框架
```verilog
`timescale 1ns / 1ps

module tb_<module_name>;
    // 参数
    localparam CLK_PERIOD = 10;  // 100MHz

    // 信号声明
    reg clk, rst_n;
    // ... 其他输入
    // ... 输出wire

    // 时钟生成
    initial clk = 0;
    always #(CLK_PERIOD/2) clk = ~clk;

    // 复位
    initial begin
        rst_n = 0;
        #(CLK_PERIOD * 10);
        rst_n = 1;
    end

    // DUT实例化
    <module_name> uut (
        .clk(clk), .rst_n(rst_n),
        // ... 端口连接
    );

    // 测试激励
    initial begin
        @(posedge rst_n);
        #(CLK_PERIOD * 5);
        // 测试场景...
        #(CLK_PERIOD * 1000);
        $finish;
    end
endmodule
```

#### 协议激励生成（UART发送帧）
```verilog
task send_uart_byte;
    input [7:0] data;
    reg parity;
    integer i;
    begin
        parity = ~(^data);  // 奇校验
        rx_serial = 0;      // 起始位
        #(BIT_PERIOD);
        for (i = 0; i < 8; i = i + 1) begin
            rx_serial = data[i];
            #(BIT_PERIOD);
        end
        rx_serial = parity;  // 校验位
        #(BIT_PERIOD);
        rx_serial = 1;       // 停止位1
        #(BIT_PERIOD);
        rx_serial = 1;       // 停止位2
        #(BIT_PERIOD);
    end
endtask

task send_control_frame;
    input [7:0] board_sel;
    input [7:0] ctrl_type;
    input [31:0] ctrl_cmd;
    reg [15:0] crc;
    begin
        // 构建32字节帧并逐字节发送...
    end
endtask
```

### 4.2 仿真工具配置（集成自chipforge skill）

#### 方法A: ChipForge工具链（推荐快速验证）

chipforge skill内置iverilog/vvp/vcd2wavedrom工具，无需额外安装：

```bash
# 工具路径（Windows）
CHIPFORGE="C:\Users\Administrator\.claude\skills\chipforge\bin"

# Step 1: 语法检查（必须先做）
cd "<工程目录>" && "${CHIPFORGE}\iverilog\iverilog.exe" -B "${CHIPFORGE}\iverilog\lib\ivl" -t null rtl/module.v

# Step 2: 编译
cd "<工程目录>" && "${CHIPFORGE}\iverilog\iverilog.exe" -B "${CHIPFORGE}\iverilog\lib\ivl" -o sim.vvp *.v tb_*.v

# Step 3: 仿真（生成VCD）
cd "<工程目录>" && "${CHIPFORGE}\iverilog\vvp.exe" sim.vvp

# Step 4: 波形分析（VCD→WaveJSON）
cd "<工程目录>" && "${CHIPFORGE}\vcd2wavedrom.exe" -i sim.vcd --top
# 如果无信号变化，用公式: -r <simulation_end_time / 500>
```

**关键规则**:
- testbench中**必须**加 `$dumpfile("sim.vcd")` 和 `$dumpvars(0, uut)`
- Windows路径中exe用反斜杠`\`，源文件路径用正斜杠`/`
- 波形分析最多重试2次，失败则调整采样率

#### 方法B: Vivado仿真（完整验证）
```tcl
# run_sim.tcl
create_project -force sim_proj ./sim_proj -part xc7z020clg484-2
add_files [glob *.v]
add_files -fileset sim_1 [glob tb_*.v]
set_property top tb_sx_top [get_filesets sim_1]
launch_simulation
run 10ms
```

#### 方法C: Verilator（高性能仿真+lint）
```bash
# lint检查（发现所有警告）
verilator --lint-only -Wall module.v

# 仿真编译
verilator --binary -Wall --assert --timing --trace-fst \
  --x-assign unique --x-initial unique \
  module_tb.sv module.sv

./obj_dir/Vmodule_tb
```

#### 知识图谱管理（chipforge-kg）

跟踪已验证的设计模式和仿真结果：
```bash
KG="${CHIPFORGE}\chipforge-kg.exe"

# 初始化项目图谱
$KG init pd_project

# 添加信号节点
echo '{"width":1,"desc":"bus B2 control path 0"}' > props.json
$KG add-node pd_project CON_B2_0 Signal "$(cat props.json)"

# 添加状态转移
$KG add-node pd_project proto_rx_fsm StateTransition '{"states":"IDLE->SYNC->RECV->CHECK->EXEC"}'

# 记录仿真结果
$KG add-node pd_project sim_result_001 SignalExample '{"test":"B2_ON","result":"PASS"}'
$KG add-relation pd_project CON_B2_0 sim_result_001 EXAMPLES
```

### 4.3 波形分析要点

| 检查项 | 方法 | 判定条件 |
|--------|------|---------|
| 帧接收 | 观察proto_exec_valid脉冲 | 收到有效帧后产生1周期高电平 |
| 三模校验 | 观察triple_err信号 | 三组不一致时为1 |
| 控制输出 | 观察CON_*信号 | 收到导通指令后变高，关断指令后变低 |
| ADC采集 | 观察ADSPI_SCLK时钟 | 1MHz SPI时钟，16bit移位 |
| 发送触发 | 观察tx_trigger | AD7616+ADS1118完成或1ms超时 |
| CRC校验 | 对比crc_out与帧中CRC字段 | 一致则CRC正确 |
| 状态寄存器 | 展开status_register各bit | 各错误位应在对应错误时置1 |

### 4.4 常见仿真问题与排查

| 问题 | 可能原因 | 排查方法 |
|------|---------|---------|
| proto_exec_valid从不为高 | 帧头/CRC/三模校验失败 | 检查discard_reason |
| CON_*输出不变化 | 板选不匹配或指令无效 | 检查bit22/21/20 |
| tx_trigger不触发 | ADC采集未完成且未超时 | 检查ad7616_valid和ads_data_valid |
| DS18B20数据全0 | 1MHz时钟分频问题或1-Wire时序不对 | 检查clk_1m频率 |
| UART接收丢字节 | 波特率不匹配 | 检查BIT_TICKS=CLK_HZ/BAUDRATE |

---

## 五、ADC采集配置知识库

### 5.1 AD7616BSTZ

| 参数 | 值 |
|------|-----|
| 通道数 | 16 (8对A/B同时采样) |
| 分辨率 | 16bit |
| 接口 | SPI硬件模式 |
| SCLK | 1MHz |
| 序列模式 | CHSEL0,1,2=111 |
| 量程 | ±5V (0~5V → 0~0x7FFF) |

通道映射见 `references/adc-channel-map.md`

### 5.2 ADS1118IDGSR

| 参数 | 值 |
|------|-----|
| 芯片数 | 2 (CS0, CS1) |
| 通道/片 | 4 (AIN0~AIN3, 单端) |
| 量程 | ±2.048V |
| 采样率 | 128 SPS |
| 模式 | 单次转换 |
| SPI时钟 | 100KHz |

配置寄存器值:
```
AIN0: 0xC583  (MUX=100)
AIN1: 0xD583  (MUX=101)
AIN2: 0xE583  (MUX=110)
AIN3: 0xF583  (MUX=111)
```

### 5.3 DS18B20

| 参数 | 值 |
|------|-----|
| 传感器数 | 4路 |
| 接口 | 1-Wire |
| 工作频率 | 1MHz (分频自100MHz) |
| 转换时间 | 750ms (12bit精度) |
| 采集周期 | 1秒 |
| 温度格式 | [15:4]=整数部分, [3:0]=小数×0.0625 |

---

## 六、CRC-16-IBM参考

```
多项式: x^16 + x^15 + x^2 + 1
反射多项式: 0xA001
初始值: 0x0000
输入: LSB优先
输出: 不做最终异或
```

Verilog实现核心:
```verilog
for (i = 0; i < 8; i = i + 1) begin
    if ((crc[0] ^ data_in[i]) == 1'b1)
        crc = (crc >> 1) ^ 16'hA001;
    else
        crc = crc >> 1;
end
```

---

## 七、脚本工具

### 7.1 快捷方式（推荐使用）

`bin/` 目录下提供了便捷的命令行入口，加入 `PATH` 后可直接调用：

```bash
# 将 bin/ 加入 PATH（在 .bashrc 或 .zshrc 中添加）
export PATH="<skill-path>/bin:$PATH"
```

| 快捷方式 | 功能 | 等效命令 |
|---------|------|---------|
| `parse-schdoc` | 解析Altium SchDoc提取信号 | `python scripts/parse_schdoc.py` |
| `parse-verilog-ports` | 解析Verilog端口声明 | `python scripts/parse_verilog_ports.py` |
| `compare-signals` | 信号比对+报告生成+XDC建议 | `python scripts/compare_signals.py` |
| `sch2rtl-check` | 一键完整流程（解析+比对） | `compare-signals --sch-dir ... --rtl-dir ...` |

快速示例：

```bash
# 一键完整比对
sch2rtl-check ./schematics ./rtl --sch-filter SOC0_ --xdc --output report.md

# 只解析原理图信号
parse-schdoc ./schematics --group --output signals.json

# 只解析Verilog端口
parse-verilog-ports ./rtl --top sx_top --recursive --format txt

# 只做信号比对（已有JSON时）
compare-signals signals.json ports.json --output report.md
```

### 7.2 Python脚本

| 脚本 | 功能 | 使用场景 |
|------|------|---------|
| `scripts/parse_schdoc.py` | 解析Altium SchDoc提取信号 | 原理图审查 |
| `scripts/parse_verilog_ports.py` | 解析Verilog端口声明 | 代码理解 |
| `scripts/compare_signals.py` | 信号比对+报告生成+XDC建议 | 硬件匹配 |

依赖安装：
```bash
pip install -r <skill-path>/requirements.txt
```

### 外部工具链（来自关联Skills）

| 工具 | 来源Skill | 路径 | 用途 |
|------|----------|------|------|
| `iverilog.exe` | chipforge | `~/.claude/skills/chipforge/bin/iverilog/` | Verilog编译 |
| `vvp.exe` | chipforge | 同上 | 仿真运行 |
| `vcd2wavedrom.exe` | chipforge | `~/.claude/skills/chipforge/bin/` | VCD→WaveJSON |
| `chipforge-kg.exe` | chipforge | 同上 | 知识图谱管理 |
| `analyze_schematic.py` | kicad | `~/.claude/skills/kicad/scripts/` | KiCad原理图分析 |
| `simulate_subcircuits.py` | spice | `~/.claude/skills/spice/scripts/` | 模拟电路仿真 |

---

## 八、模拟电路验证（集成自spice skill）

当原理图中检测到以下模拟子电路时，可转交spice skill进行仿真验证：

| 子电路类型 | 检测特征 | 验证内容 |
|-----------|---------|---------|
| RC/LC滤波器 | R+C/L串联/并联 | 截止频率、衰减 |
| 分压器 | 串联电阻分压 | 分压比、负载效应 |
| LDO稳压器 | LDO芯片+输出电容 | 输出纹波、压差 |
| 开关电源 | Buck/Boost芯片 | 效率、纹波 |
| 运放电路 | 运放+反馈网络 | 增益、带宽、稳定性 |
| 晶振电路 | 晶振+负载电容 | 负载电容匹配 |
| ESD保护 | TVS/钳位二极管 | 钳位电压 |

使用方法：
```bash
# 如果安装了ngspice
python ~/.claude/skills/spice/scripts/simulate_subcircuits.py \
  --analyzer-output schematic_analysis.json --simulator ngspice
```

spice skill内置~100种常见运放的行为模型（含实际GBW/压摆率参数）。

---

## 九、KiCad项目支持（集成自kicad skill）

当遇到KiCad项目文件时，调用kicad skill的分析器：

```bash
# 原理图分析（提取元件、网络、BOM、信号检测）
python ~/.claude/skills/kicad/scripts/analyze_schematic.py project.kicad_sch -o analysis.json

# PCB分析
python ~/.claude/skills/kicad/scripts/analyze_pcb.py board.kicad_pcb -o pcb_analysis.json

# Gerber分析
python ~/.claude/skills/kicad/scripts/analyze_gerbers.py gerber_dir/ -o gerber_analysis.json
```

kicad skill提供62+种信号检测器（电源调节器、滤波器、反馈网络等），其JSON输出可作为本Skill信号比对的输入源。

---

## 十、增长日志

| 日期 | 变更 | 原因 |
|------|------|------|
| 2026-04-02 | 初始创建 | Altium SchDoc + Verilog比对（配电板项目） |
| 2026-04-02 | 扩展为全流程Skill | 增加代码理解、仿真、协议、ADC配置知识 |
| 2026-04-02 | 集成关联Skills | 整合verilog编码规范、chipforge工具链、spice模拟验证、kicad分析器 |

## 十一、已知限制与改进方向

### 当前限制
- SchDoc二进制解析可能遗漏部分网络名
- 不解析Altium Harness文件(.Harness)
- 管脚物理位置需要PCB或XDC文件
- KiCad支持依赖kicad skill（本Skill专注Altium）

### 已集成能力
- [x] Verilog编码规范（from verilog skill）
- [x] iverilog/vvp仿真工具链（from chipforge skill）
- [x] VCD波形分析（from chipforge skill）
- [x] 知识图谱管理（from chipforge skill）
- [x] SPICE模拟电路验证（from spice skill）
- [x] KiCad项目分析入口（from kicad skill）

### 改进方向（可成长点）
- [ ] 增加XDC/UCF约束文件解析与校验
- [ ] 增加Vivado项目文件(.xpr)解析
- [ ] 增加时序约束审查（setup/hold分析）
- [ ] 增加功耗评估辅助
- [ ] 增加更多ADC/DAC芯片配置模板
- [ ] 增加更多通信协议模板（SPI/I2C/1553B）
- [ ] 增加自动testbench生成脚本
- [ ] 增加波形自动检查脚本（VCD解析）
- [ ] 增加Altium PCB管脚坐标提取
- [ ] 增加Verilator lint集成（from verilog skill）
- [ ] 增加SVA断言自动生成
