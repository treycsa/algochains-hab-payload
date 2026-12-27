# vivado -mode batch -source build.tcl   (writes build/; does not touch a board)
set here [file dirname [file normalize [info script]]]
file mkdir $here/build
set_param general.maxThreads 1
read_verilog [list $here/top.v $here/../../timestamp/rtl/timestamp_core.v]
read_xdc $here/nexys.xdc
synth_design -top top_nexys -part xc7a100tcsg324-1
opt_design; place_design; route_design
report_timing_summary -file $here/build/timing.rpt
report_utilization    -file $here/build/utilization.rpt
report_drc            -file $here/build/drc.rpt
puts "WNS [get_property SLACK [get_timing_paths -setup]] WHS [get_property SLACK [get_timing_paths -hold]]"
write_bitstream -force $here/build/twin.bit
