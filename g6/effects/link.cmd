/* Same memory map as the stock G6 effects: code at 0, tables at 0x80000000. The pedal relocates both. */
MEMORY
{
    CODE  : origin = 0x00000000, length = 0x00028000
    TABLE : origin = 0x80000000, length = 0x00028000
}
SECTIONS
{
    .text  > CODE
    .const > TABLE
}
