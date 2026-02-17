library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity cpu is
  port(
    clk         : in  std_logic;
    rst         : in  std_logic;
    mem_addr    : out std_logic_vector(5 downto 0); -- address sent to memory
    mem_data_in : in  std_logic_vector(5 downto 0)  -- data read from memory at mem_addr
  );
end entity cpu;

architecture rtl of cpu is
  constant DATA_W : integer := 6;
  constant ADDR_W : integer := 6;

  constant MODULUS : integer := 2 ** DATA_W; -- 64 for DATA_W=6

  -- registers R0..R3
  type reg_file_t is array (0 to 3) of std_logic_vector(DATA_W-1 downto 0);
  signal R : reg_file_t := (others => (others => '0'));

  signal PC   : std_logic_vector(ADDR_W-1 downto 0) := (others => '0'); -- word address
  signal IR0  : std_logic_vector(DATA_W-1 downto 0) := (others => '0'); -- first word of instr
  signal IR1  : std_logic_vector(DATA_W-1 downto 0) := (others => '0'); -- second word of instr

  -- control FSM states (two-word fetch)
  type state_t is (S0_FETCH1, S1_FETCH2, S2_EXECUTE);
  signal state : state_t := S0_FETCH1;

begin
  -- expose address to memory (combinational from PC)
  mem_addr <= PC;

  process(clk)
    -- local variables for execute stage
    variable v_opcode : std_logic_vector(2 downto 0);
    variable v_rx     : integer;
    variable v_ry     : integer;
    variable v_imm    : integer;
    variable a_int    : integer;
    variable b_int    : integer;
    variable res_int  : integer;
    variable i_var    : integer;
  begin
    if rising_edge(clk) then
      if rst = '1' then
        PC <= (others => '0');
        IR0 <= (others => '0');
        IR1 <= (others => '0');
        R  <= (others => (others => '0'));
        state <= S0_FETCH1;
        report "CPU-LOG: Reset asserted. PC,R cleared." severity note;
      else
        case state is
          when S0_FETCH1 =>
            if rst = '0' then
              report "CPU-LOG: time=" & time'image(now) &
                     " STATE=S0_FETCH1 PC=" & integer'image(to_integer(unsigned(PC))) &
                     " mem_data_in=" & integer'image(to_integer(unsigned(mem_data_in))) &
                     " R0=" & integer'image(to_integer(unsigned(R(0)))) &
                     " R1=" & integer'image(to_integer(unsigned(R(1)))) &
                     " R2=" & integer'image(to_integer(unsigned(R(2)))) &
                     " R3=" & integer'image(to_integer(unsigned(R(3)))) severity note;
            end if;

            -- latch first word from memory (mem_data_in reflects mem_addr = PC)
            IR0 <= mem_data_in;
            -- increment PC to point to second word
            PC <= std_logic_vector(unsigned(PC) + 1);
            state <= S1_FETCH2;

          when S1_FETCH2 =>
            if rst = '0' then
              report "CPU-LOG: time=" & time'image(now) &
                     " STATE=S1_FETCH2 PC=" & integer'image(to_integer(unsigned(PC))) &
                     " mem_data_in=" & integer'image(to_integer(unsigned(mem_data_in))) &
                     " IR0(prev)=" & integer'image(to_integer(unsigned(IR0))) severity note;
            end if;

            -- latch second word
            IR1 <= mem_data_in;
            -- increment PC to point to next instruction (by default)
            PC <= std_logic_vector(unsigned(PC) + 1);
            state <= S2_EXECUTE;

          when S2_EXECUTE =>
            -- decode fields locally into variables
            v_opcode := IR0(5 downto 3);
            v_rx     := to_integer(unsigned(IR0(2 downto 1)));
            -- for reg-reg ops, ry in IR1[5:4]; for immed/jump IR1 is imm/address
            v_ry     := to_integer(unsigned(IR1(5 downto 4)));
            v_imm    := to_integer(unsigned(IR1));

            if rst = '0' then
              report "CPU-LOG: time=" & time'image(now) &
                     " STATE=S2_EXECUTE PC(next)=" & integer'image(to_integer(unsigned(PC))) &
                     " OPC=" & integer'image(to_integer(unsigned(v_opcode))) &
                     " RX=" & integer'image(v_rx) &
                     " R_rx(before)=" & integer'image(to_integer(unsigned(R(v_rx)))) &
                     " R_ry(before)=" & integer'image(to_integer(unsigned(R(v_ry)))) &
                     " IR1=" & integer'image(v_imm) severity note;
            end if;

            -- execute based on opcode
            if v_opcode = "000" then   -- LOAD Rx, imm6
              R(v_rx) <= IR1;
            elsif v_opcode = "001" then -- ADD Rx, Ry
              a_int := to_integer(unsigned(R(v_rx)));
              b_int := to_integer(unsigned(R(v_ry)));
              res_int := (a_int + b_int) mod MODULUS;
              R(v_rx) <= std_logic_vector(to_unsigned(res_int, DATA_W));
            elsif v_opcode = "010" then -- SUB Rx, Ry
              a_int := to_integer(unsigned(R(v_rx)));
              b_int := to_integer(unsigned(R(v_ry)));
              res_int := (a_int - b_int);
              res_int := ((res_int mod MODULUS) + MODULUS) mod MODULUS;
              R(v_rx) <= std_logic_vector(to_unsigned(res_int, DATA_W));
            elsif v_opcode = "011" then -- JNZ Rx, addr6
              if to_integer(unsigned(R(v_rx))) /= 0 then
                PC <= IR1;
              end if;
            elsif v_opcode = "100" then -- MUL Rx, Ry (hardware multiplier)
              a_int := to_integer(unsigned(R(v_rx)));
              b_int := to_integer(unsigned(R(v_ry)));
              res_int := (a_int * b_int) mod MODULUS;
              R(v_rx) <= std_logic_vector(to_unsigned(res_int, DATA_W));
            elsif v_opcode = "101" then -- DIV Rx, Ry
              a_int := to_integer(unsigned(R(v_rx)));
              b_int := to_integer(unsigned(R(v_ry)));
              if b_int = 0 then
                res_int := 0;
                if rst = '0' then
                  report "CPU-WARN: DIV by zero at PC=" & integer'image(to_integer(unsigned(PC))) severity warning;
                end if;
              else
                res_int := a_int / b_int; -- integer division (floor)
              end if;
              R(v_rx) <= std_logic_vector(to_unsigned(res_int mod MODULUS, DATA_W));
            elsif v_opcode = "110" then -- POW Rx, Ry (software: repeated multiply, modulo MODULUS)
              a_int := to_integer(unsigned(R(v_rx))); -- base
              b_int := to_integer(unsigned(R(v_ry))); -- exponent (0..63)
              -- define 0^0 = 1
              res_int := 1;
              if b_int > 0 then
                for i_var in 1 to b_int loop
                  res_int := (res_int * a_int) mod MODULUS;
                end loop;
              end if;
              R(v_rx) <= std_logic_vector(to_unsigned(res_int mod MODULUS, DATA_W));
            else
              -- opcode not implemented / reserved
              if rst = '0' then
                report "CPU-WARN: Unknown opcode (" & integer'image(to_integer(unsigned(v_opcode))) & ")." severity warning;
              end if;
            end if;

            if rst = '0' then
              report "CPU-LOG: time=" & time'image(now) &
                     " STATE=S2_EXECUTE-after PC=" & integer'image(to_integer(unsigned(PC))) &
                     " R0=" & integer'image(to_integer(unsigned(R(0)))) &
                     " R1=" & integer'image(to_integer(unsigned(R(1)))) &
                     " R2=" & integer'image(to_integer(unsigned(R(2)))) &
                     " R3=" & integer'image(to_integer(unsigned(R(3)))) severity note;
            end if;

            -- go fetch next instruction (PC already points to next by default or modified by JNZ)
            state <= S0_FETCH1;

          when others =>
            report "CPU-LOG: Unknown state; resetting to S0_FETCH1" severity warning;
            state <= S0_FETCH1;
        end case;
      end if;
    end if;
  end process;

end architecture rtl;
