// SPDX-License-Identifier: GPL-2.0-or-later
//! Programma di prova: dice da quale file è stato avviato, aspetta due secondi e torna al menu.
#![no_std]
#![no_main]
use core::time::Duration;
use uefi::{Status, boot, entry, println, proto::{device_path::text::{AllowShortcuts, DisplayOnly}, loaded_image::LoadedImage}};

#[entry]
fn main() -> Status {
    let _ = uefi::helpers::init();
    if let Ok(io) = boot::open_protocol_exclusive::<LoadedImage>(boot::image_handle())
        && let Some(file) = io.file_path()
        && let Ok(nome) = file.to_string16(DisplayOnly(true), AllowShortcuts(false))
    {
        println!("PROVA AVVIATA: {nome}");
    }
    boot::stall(Duration::from_secs(2));
    Status::SUCCESS
}
