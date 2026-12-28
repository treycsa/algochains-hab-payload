create_clock -name clk100 -period 10.000 [get_ports CLK100MHZ]
set_property -dict { PACKAGE_PIN E3  IOSTANDARD LVCMOS33 } [get_ports CLK100MHZ]
set_property -dict { PACKAGE_PIN C12 IOSTANDARD LVCMOS33 } [get_ports CPU_RESETN]
set_property -dict { PACKAGE_PIN D4  IOSTANDARD LVCMOS33 } [get_ports UART_RXD_OUT]
set_property -dict { PACKAGE_PIN H17 IOSTANDARD LVCMOS33 } [get_ports LED0]
# Pmod JA pin 1. The pull-up keeps an unplugged input quiet (no rising edges).
set_property -dict { PACKAGE_PIN C17 IOSTANDARD LVCMOS33 PULLTYPE PULLUP } [get_ports PPS]
# Asynchronous by design: the first synchroniser stage and the reset assert.
set_false_path -from [get_ports {PPS CPU_RESETN}]
set_false_path -to [get_ports {UART_RXD_OUT LED0}]
set_property CFGBVS VCCO [current_design]
set_property CONFIG_VOLTAGE 3.3 [current_design]
