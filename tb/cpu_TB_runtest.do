SetActiveLib -work
comp -include "$dsn\src\cpu_div_pow.vhd" 
comp -include "$dsn\src\TestBench\cpu_TB.vhd" 
asim +access +r cpu_TB_div_pow 
wave 
wave -noreg clk
wave -noreg rst
wave -noreg mem_addr
wave -noreg mem_data_in
# The following lines can be used for timing simulation
# acom <backannotated_vhdl_file_name>
# comp -include "$dsn\src\TestBench\cpu_TB_tim_cfg.vhd" 
# asim +access +r TIMING_FOR_cpu 
