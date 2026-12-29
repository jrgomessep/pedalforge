/* PFHALF: PFPASS at half the volume (-6 dB). Hearing the drop proves that our code runs; it can only get quieter. */
#define GAIN 0.5f
#define LABEL "PF Half"
#define PfPass PfHalf
#define Fx_PfPass Fx_PfHalf
#define Fx_PfPass_none Fx_PfHalf_none
#define Dll_PfPass Dll_PfHalf
#include "pfpass.c"
