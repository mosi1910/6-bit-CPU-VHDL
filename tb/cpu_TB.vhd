library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity cpu_TB_div_pow is
end entity cpu_TB_div_pow;

architecture sim of cpu_TB_div_pow is
  constant DATA_W : integer := 6;
  constant ADDR_W : integer := 6;
  constant MEM_SIZE : integer := 64;

  type mem_t is array (0 to MEM_SIZE-1) of std_logic_vector(DATA_W-1 downto 0);
  signal MEM : mem_t := (others => (others => '0'));

  signal clk        : std_logic := '0';
  signal rst        : std_logic := '1';
  signal mem_addr   : std_logic_vector(ADDR_W-1 downto 0);
  signal mem_data_in: std_logic_vector(DATA_W-1 downto 0);

  component cpu
    port(
      clk         : in  std_logic;
      rst         : in  std_logic;
      mem_addr    : out std_logic_vector(ADDR_W-1 downto 0);
      mem_data_in : in  std_logic_vector(DATA_W-1 downto 0)
    );
  end component;

begin
  UUT: cpu
    port map(
      clk => clk,
      rst => rst,
      mem_addr => mem_addr,
      mem_data_in => mem_data_in
    );

  -- combinational memory read
  mem_data_in <= MEM(to_integer(unsigned(mem_addr)));

  -- clock generator (20 ns period)
  clk_proc: process
  begin
    while now < 100 ms loop
      clk <= '0'; wait for 10 ns;
      clk <= '1'; wait for 10 ns;
    end loop;
    wait;
  end process;

  -- initialize memory and control reset sequencing
  init_proc: process
  begin
    -- Program: tests for LOAD/ADD/SUB/MUL/DIV/POW (each instruction occupies two words)
    MEM(0) <= std_logic_vector(to_unsigned(0, DATA_W));
    MEM(1) <= std_logic_vector(to_unsigned(8, DATA_W));
    MEM(2) <= std_logic_vector(to_unsigned(2, DATA_W));
    MEM(3) <= std_logic_vector(to_unsigned(6, DATA_W));
    MEM(4) <= std_logic_vector(to_unsigned(4, DATA_W));
    MEM(5) <= std_logic_vector(to_unsigned(0, DATA_W));
    MEM(6) <= std_logic_vector(to_unsigned(12, DATA_W));
    MEM(7) <= std_logic_vector(to_unsigned(0, DATA_W));
    MEM(8) <= std_logic_vector(to_unsigned(12, DATA_W));
    MEM(9) <= std_logic_vector(to_unsigned(16, DATA_W));
    MEM(10) <= std_logic_vector(to_unsigned(38, DATA_W));
    MEM(11) <= std_logic_vector(to_unsigned(16, DATA_W));
    MEM(12) <= std_logic_vector(to_unsigned(0, DATA_W));
    MEM(13) <= std_logic_vector(to_unsigned(20, DATA_W));
    MEM(14) <= std_logic_vector(to_unsigned(2, DATA_W));
    MEM(15) <= std_logic_vector(to_unsigned(4, DATA_W));
    MEM(16) <= std_logic_vector(to_unsigned(40, DATA_W));
    MEM(17) <= std_logic_vector(to_unsigned(16, DATA_W));
    MEM(18) <= std_logic_vector(to_unsigned(0, DATA_W));
    MEM(19) <= std_logic_vector(to_unsigned(3, DATA_W));
    MEM(20) <= std_logic_vector(to_unsigned(2, DATA_W));
    MEM(21) <= std_logic_vector(to_unsigned(4, DATA_W));
    MEM(22) <= std_logic_vector(to_unsigned(48, DATA_W));
    MEM(23) <= std_logic_vector(to_unsigned(16, DATA_W));
    -- keep reset asserted while MEM is initialized
    rst <= '1';
    wait for 300 ns;
    rst <= '0';

    -- run long enough for all instructions to execute
    wait for 200 us;

    report "TB: Simulation finished." severity note;
    wait;
  end process init_proc;

end architecture sim;
