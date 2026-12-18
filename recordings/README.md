# Reference audio

Original WAV files from the [DCASE 2020 Task 2 Development Dataset](https://doi.org/10.5281/zenodo.3678171), Yuma Koizumi, Yohei Kawaguchi, Keisuke Imoto, Toshiki Nakamura, Yuki Nikaido, Ryo Tanabe, Harsh Purohit, Kaori Suefusa, Takashi Endo, Masahito Yasuda and Noboru Harada (2020). The pump and fan recordings come from [MIMII](https://doi.org/10.5281/zenodo.3384388), Harsh Purohit et al. (Hitachi). Original machine sounds include environmental noise.

These recordings and exported PCM derived from them are licensed under [Creative Commons Attribution-NonCommercial-ShareAlike 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Keep attribution with audio and respect the license, including its noncommercial restriction. No endorsement implied. Review permissions before commercial use.

The subset retains original ZIP paths and file names. Machine ID 00, first 42 normal training clips and first four normal and four anomalous test clips for each of pump and fan. WAV bytes are unchanged. The checker converts PCM16 to float32 by dividing by 32768. Downloaded evidence contains these converted mono samples under anonymous keys at 16 kHz. The preview player scales back to signed 16-bit. No original sensor coordinates, dimensions, RPM or component-level fault labels are inferred.
