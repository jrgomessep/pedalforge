# Firmware disassembly (G3 and G5)

[Português](disassembly.pt-BR.md)

How to turn Zoom's firmware into DSP assembly listings (`.dis` files). This is how Bomber's audio routine, the knob handling and the G5 addresses (found from the G3 ones) were worked out. The G5 analysis tools ([`g5/`](../../g5/README.md#analysis-tools)) read these listings.

The script that did step 3 is not in this repository. It derives from `firmware/wrap_for_dis6x.py` in [`repeat98/ZoomMultistompZDL`](https://github.com/repeat98/ZoomMultistompZDL), which publishes no licence (see [`THIRD_PARTY.md`](../../THIRD_PARTY.md)). So this guide describes what has to be done, based on the public ELF and TI C6000 ABI specifications, and everyone writes their own script.

## 1. Tools

- **TI C6000 Code Generation Tools** (tested with v8.5.0.LTS), free from Texas Instruments' website. They include `dis6x` (disassembler) and `cl6x` (compiler/assembler). Both pedals have a **C674x** DSP core.
- Python with the project's dependencies (`requirements.txt`).

## 2. Extract the firmware sections

Each loadable section of the AIS stream becomes a `secNN_<address>.bin` file, with the load address in hex in the name.

```sh
# G3 (firmware 2.10)
python g3/g3_extract.py "<Zoom G3v2 G3X System v2.10 Updater.exe>" g3/work/sections_2.10

# G5 (firmware 1.20)
python g5/g5_resources.py "<Zoom G5 System v1.20 Updater.exe>" g5/work/bin_resource.bin
python g5/g5_sections.py g5/work/bin_resource.bin g5/work/sections_1.20
```

The `work/` folders are kept out of git, because their contents are Zoom firmware.

## 3. Wrap each section in an ELF

`dis6x` doesn't read raw bytes, only ELF files. For each `secNN_<address>.bin`, build a minimal ELF with:

- **Header:** 32-bit, little-endian ELF, machine `EM_TI_C6000` (140).
- **One `PT_LOAD` program header** with the address from the file name and the section size.
- **One section with the bytes**, loaded at that same address:
  - **code** section: `SHF_ALLOC | SHF_EXECINSTR`;
  - **data** section: `SHF_ALLOC | SHF_WRITE`, without `SHF_EXECINSTR`, so `dis6x` doesn't try to decode it as instructions.
- **TI's attribute sections**, `.c6xabi.attributes` (type `SHT_C6000_ATTRIBUTES`, `0x70000003`) and `.TI.section.flags` (type `0x7F000005`). They tell `dis6x` the code is C674x with compact 16-bit instructions. Without them, half the firmware shows up as `.word`.

The easiest way to get those two attribute sections is to let TI's compiler generate them and copy them:

```sh
# probe.asm: any minimal function, for example
#         .sect ".text"
#         .global probe
# probe:  B .S2 B3
#         NOP 5
cl6x -mv6740 --abi=eabi -c probe.asm     # produces probe.obj
```

Read the `.c6xabi.attributes` and `.TI.section.flags` sections from `probe.obj` (any ELF reader works, even a short script using `struct`) and copy their bytes into each ELF you build.

Use **one ELF per section**: the internal memory range (`0x1180xxxx`) has gaps between sections.

**Known data sections:**

| Firmware | Data sections |
|---|---|
| G3 2.10 | `sec09_c0064dc0`, `sec11_c00c93f8` |
| G5 1.20 | `sec07_c0084a60`, `sec09_c0115880` |

## 4. Run `dis6x`

```sh
dis6x secNN_<address>.out secNN_<address>.dis
```

Run it on the code sections only. Keep the listings in `g3/work/dis_2.10` and `g5/work/dis_1.20`, the folders `g5/g3_g5_match.py` uses by default.

## 5. Check

- Floating-point instructions (`ADDSP`, `MPYSP`…) show up in the effect routines. That confirms the C674x core.
- Hardly any `.word` is left in the middle of code. If there is a lot, the attribute sections from step 3 are missing.
- The line addresses start at the address in the file name.
