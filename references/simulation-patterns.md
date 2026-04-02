# 仿真模式与设计模式参考

## 一、Vivado仿真工作流

### 快速仿真脚本
```tcl
# run_sim.tcl — 放在工程目录下
create_project -force sim_proj ./sim_proj -part xc7z020clg484-2
add_files [glob *.v]
add_files -fileset sim_1 [glob tb_*.v]
set_property top tb_sx_top [get_filesets sim_1]
launch_simulation
run 10ms
```

### Vivado仿真常用命令
```tcl
restart                          # 重置仿真
run 1ms                          # 运行1ms
run -all                         # 运行到$finish
add_wave {{/tb/uut/status_register}}  # 添加波形
add_wave -radix hex {{/tb/uut/proto_ctrl_cmd1}}
```

### Icarus Verilog快速验证
```bash
iverilog -o sim.vvp -s tb_sx_top *.v tb_*.v
vvp sim.vvp
# 如果testbench中有$dumpfile/$dumpvars:
gtkwave dump.vcd &
```

---

## 二、协议测试激励模板

### 2.1 UART字节发送任务
```verilog
localparam BIT_PERIOD = 2000;  // 500Kbps @ ns分辨率

task send_uart_byte;
    input [7:0] data;
    reg parity;
    integer i;
    begin
        parity = ~(^data);  // 奇校验
        rx_serial = 0;      // 起始位
        #(BIT_PERIOD);
        for (i = 0; i < 8; i = i + 1) begin
            rx_serial = data[i];  // LSB优先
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
```

### 2.2 完整控制帧发送任务
```verilog
task send_control_frame;
    input [7:0]  board_sel;
    input [7:0]  ctrl_type;
    input [31:0] ctrl_cmd;
    input [15:0] timestamp;
    reg [7:0] frame [0:31];
    reg [15:0] crc;
    integer i, j;
    begin
        // 构建帧
        frame[0]  = 8'h5A; frame[1]  = 8'hA5;
        frame[2]  = 8'h5A; frame[3]  = 8'hA5;
        frame[4]  = 8'h7E; frame[5]  = 8'h81;
        frame[6]  = 8'h20; frame[7]  = 8'h00;
        frame[8]  = timestamp[7:0]; frame[9] = timestamp[15:8];

        // 三组相同（三模一致）
        for (j = 0; j < 3; j = j + 1) begin
            frame[10 + j*6] = board_sel;
            frame[11 + j*6] = ctrl_type;
            frame[12 + j*6] = ctrl_cmd[7:0];
            frame[13 + j*6] = ctrl_cmd[15:8];
            frame[14 + j*6] = ctrl_cmd[23:16];
            frame[15 + j*6] = ctrl_cmd[31:24];
        end

        // CRC-16-IBM 计算 (覆盖 byte 0~27)
        crc = 16'h0000;
        for (i = 0; i < 28; i = i + 1) begin
            crc = crc ^ {8'h00, frame[i]};
            for (j = 0; j < 8; j = j + 1) begin
                if (crc[0])
                    crc = (crc >> 1) ^ 16'hA001;
                else
                    crc = crc >> 1;
            end
        end
        frame[28] = crc[7:0];
        frame[29] = crc[15:8];
        frame[30] = 8'hAA;
        frame[31] = 8'h55;

        // 逐字节UART发送
        for (i = 0; i < 32; i = i + 1)
            send_uart_byte(frame[i]);
    end
endtask
```

### 2.3 典型测试场景

```verilog
initial begin
    rx_serial = 1;  // UART空闲高
    @(posedge rst_n);
    #10000;

    // 场景1: 仪器配电 - 导通B2
    $display("=== Test 1: Turn ON B2 ===");
    send_control_frame(
        8'hF1,           // board_sel: 高4位=1111, 低4位=0001
        8'h11,           // ctrl_type: 仪器配电
        32'h0000_0008,   // ctrl_cmd: B2=(1,0)=导通, 其余不变
        16'h0000         // timestamp
    );
    #100000;

    // 场景2: 火工配电 - 导通ZHD
    $display("=== Test 2: Turn ON ZHD ===");
    send_control_frame(
        8'hF1,           // board_sel
        8'h12,           // ctrl_type: 火工品配电
        32'h0000_0002,   // ctrl_cmd: ZHD=(1,0)=导通
        16'h0001
    );
    #100000;

    // 场景3: 错误帧 - 三模不一致（修改一个字节）
    // 需要自行构建不一致的帧...

    // 场景4: 错误帧 - CRC错误
    // 修改CRC字段为错误值...

    #1000000;
    $finish;
end
```

---

## 三、Virtual设备模型

### 3.1 AD7616虚拟模型要点
```verilog
// 关键行为：
// 1. CONV上升沿触发转换
// 2. BUSY高电平期间不可读取
// 3. CS_N下降沿后开始SPI传输
// 4. MISOA/MISOB同时输出A/B通道数据
// 5. 16bit MSB优先移出
```

### 3.2 ADS1118虚拟模型要点
```verilog
// 关键行为：
// 1. CS下降沿开始传输
// 2. 32bit传输: 发送16bit配置 + 接收16bit数据
// 3. SPI Mode 1 (CPOL=0, CPHA=1): 下降沿采样
// 4. 当前传输读取的是上次转换的结果
// 5. SS=1(bit15)触发单次转换
```

### 3.3 DS18B20虚拟模型要点
```verilog
// 1-Wire协议要点：
// 复位: 主机拉低480us → 释放 → 等待70us存在脉冲
// 写1: 拉低6us → 释放64us
// 写0: 拉低60us → 释放10us
// 读: 拉低6us → 采样 → 释放54us
// 命令: 0xCC(跳过ROM) → 0x44(启动转换) → 等750ms
//       0xCC → 0xBE(读暂存器) → 读9字节
```

---

## 四、波形检查点

### 4.1 协议接收波形检查
```
时间轴:
|--rx数据--|--帧解析--|--三模校验--|--执行--|

检查信号:
1. proto_rx_byte + proto_rx_valid      → 每字节一个脉冲
2. proto_exec_valid                     → 有效帧解析完成后一个脉冲
3. proto_frame_discard + discard_reason → 无效帧丢弃原因
4. status_register[30:23]              → 各错误位变化
```

### 4.2 控制执行波形检查
```
检查信号:
1. pd0_con_zd / pd1_con_zd            → 转电控制
2. CON_B2_0 / CON_B2_1                → 母线B2双路控制
3. CON_ZHD_0 / CON_ZHD_1              → 火工转电双路控制
4. status_register[22:20]             → 执行错误状态
```

### 4.3 采集波形检查
```
AD7616:
1. ADSPI_CONV脉冲 → ADSPI_BUSY拉高 → BUSY拉低 → CS_N拉低 → 16bit移位
2. 完成16通道后 ad7616_valid 脉冲

ADS1118:
1. LSX_ACQ_CS0拉低 → 32bit传输 → CS0拉高 → 等待转换
2. 4通道轮询完 → 切换CS1 → 再4通道
3. 两组都完 → ads_data_valid 脉冲

发送触发:
1. ad7616_valid=1 AND ads_data_valid=1 → tx_trigger
2. 或 acq_timeout(1ms) → tx_trigger
```

---

## 五、设计模式积累

### 已验证模式

| 模式名 | 描述 | 应用场景 |
|--------|------|---------|
| 双路独立三模判断 | 两个driver实例各自独立验证三组数据一致性 | 安全关键控制 |
| 2bit对控制编码 | 10=导通, 01=关断, 00=不变, 11=错误 | 配电开关控制 |
| 板选高低位验证 | 高4位固定1111 + 低4位匹配SEL | 多板卡系统 |
| 采集完成OR超时触发 | AD+ADS都完成或1ms超时启动发送 | 数据采集系统 |
| 2级同步寄存器 | 外部IO→s1→s2 | 跨时钟域/亚稳态消除 |
| CRC-16-IBM帧保护 | 反射多项式0xA001, 初值0 | 通信协议 |
| 奇校验UART | 1起始+8数据+1奇校验+2停止 | 航天通信 |
| 1-Wire时分复用 | 4路DS18B20独立1-Wire总线 | 多点温度采集 |
