// SPDX-License-Identifier: GPL-2.0-or-later
//! Menu di avvio UEFI con l'aspetto di OpenCanopy.
//!
//! Legge `\EFI\hml-menu\menu.cfg` dal disco da cui è partito, mostra le voci e avvia il file .efi scelto. Non scrive
//! nulla sui dischi. Senza tema, o senza schermo grafico, le stesse voci compaiono come elenco di testo.
#![no_std]
#![no_main]
extern crate alloc;

mod canopy;
mod ui;

use alloc::{string::String, vec::Vec};
use canopy::{Flavour, Theme};
use core::time::Duration;
use uefi::{
    CString16, Handle, Status,
    boot::{self, LoadImageSource, OpenProtocolAttributes, OpenProtocolParams, ScopedProtocol},
    entry,
    fs::FileSystem,
    println,
    proto::{
        BootPolicy, ProtocolPointer,
        console::{gop::GraphicsOutput, text::{Key, ScanCode}},
        device_path::{DevicePath, build::{self, DevicePathBuilder}},
        loaded_image::LoadedImage,
        media::fs::SimpleFileSystem,
    },
    system,
};

const CONFIG: &str = "\\EFI\\hml-menu\\menu.cfg";

struct Voce {
    nome: String,
    tipo: Flavour,
    file: String,
}

/// Senza toglierlo agli altri: `open_protocol_exclusive` scollegherebbe i driver del firmware dallo schermo e dai dischi.
fn apri<P: ProtocolPointer + ?Sized>(handle: Handle) -> Option<ScopedProtocol<P>> {
    // SAFETY: il menu usa il protocollo solo mentre i servizi di avvio sono attivi e non lo tiene durante l'avvio altrui.
    unsafe {
        boot::open_protocol::<P>(
            OpenProtocolParams { handle, agent: boot::image_handle(), controller: None },
            OpenProtocolAttributes::GetProtocol,
        )
    }
    .ok()
}

/// Righe `voce=Nome|apple, windows o altro|\percorso\del\file.efi` e `attesa=secondi` (0: aspetta sempre).
fn leggi_config(testo: &str) -> (Vec<Voce>, u32) {
    let (mut voci, mut attesa) = (Vec::new(), 0);
    for riga in testo.lines().map(str::trim) {
        if let Some(resto) = riga.strip_prefix("voce=") {
            let mut parti = resto.splitn(3, '|').map(str::trim);
            if let (Some(nome), Some(tipo), Some(file)) = (parti.next(), parti.next(), parti.next())
                && !file.is_empty()
            {
                let tipo = match tipo {
                    "apple" => Flavour::Apple,
                    "windows" => Flavour::Windows,
                    _ => Flavour::Other,
                };
                voci.push(Voce { nome: nome.into(), tipo, file: file.replace('/', "\\") });
            }
        } else if let Some(secondi) = riga.strip_prefix("attesa=") {
            attesa = secondi.trim().parse().unwrap_or(0);
        }
    }
    (voci, attesa)
}

fn disco_di_avvio() -> Option<Handle> {
    apri::<LoadedImage>(boot::image_handle())?.device()
}

/// Avvia `file` dal primo disco che lo contiene, a cominciare da quello del menu. Torna solo se il programma finisce.
fn avvia(file: &str) -> Result<(), Status> {
    let percorso = CString16::try_from(file).map_err(|_| Status::INVALID_PARAMETER)?;
    let primo = disco_di_avvio();
    let altri = boot::find_handles::<SimpleFileSystem>().unwrap_or_default();
    for disco in primo.into_iter().chain(altri.into_iter().filter(|h| Some(*h) != primo)) {
        let Some(sfs) = apri::<SimpleFileSystem>(disco) else { continue };
        if !FileSystem::new(sfs).try_exists(&*percorso).unwrap_or(false) {
            continue;
        }
        let Some(radice) = apri::<DevicePath>(disco) else { continue };
        let mut memoria = Vec::new();
        let mut costruttore = DevicePathBuilder::with_vec(&mut memoria);
        for nodo in radice.node_iter() {
            costruttore = costruttore.push(&nodo).map_err(|_| Status::OUT_OF_RESOURCES)?;
        }
        let completo = costruttore
            .push(&build::media::FilePath { path_name: &percorso })
            .and_then(DevicePathBuilder::finalize)
            .map_err(|_| Status::OUT_OF_RESOURCES)?;
        let immagine = boot::load_image(
            boot::image_handle(),
            LoadImageSource::FromDevicePath { device_path: completo, boot_policy: BootPolicy::ExactMatch },
        )
        .map_err(|e| e.status())?;
        drop(radice);
        return boot::start_image(immagine).map_err(|e| e.status());
    }
    Err(Status::NOT_FOUND)
}

fn testo(voci: &[Voce], scelta: usize) {
    let _ = system::with_stdout(|o| o.clear());
    println!("HackMate-Live - menu di avvio / boot menu\r\n");
    for (i, voce) in voci.iter().enumerate() {
        println!(" {} {}. {}\r", if i == scelta { '>' } else { ' ' }, i + 1, voce.nome);
    }
}

#[entry]
fn main() -> Status {
    if uefi::helpers::init().is_err() {
        return Status::ABORTED;
    }
    // Il firmware riavvia da solo dopo 5 minuti se un programma non glielo impedisce.
    let _ = boot::set_watchdog_timer(0, 0x1_0000, None);
    let Some(mut volume) = disco_di_avvio().and_then(apri::<SimpleFileSystem>).map(FileSystem::new) else {
        println!("Disco di avvio non leggibile / cannot read the boot disk");
        return Status::NOT_FOUND;
    };
    let config = CString16::try_from(CONFIG).ok().and_then(|p| volume.read(&*p).ok());
    let (voci, mut attesa) = leggi_config(&String::from_utf8_lossy(&config.unwrap_or_default()));
    if voci.is_empty() {
        println!("Nessuna voce in / no entries in {CONFIG}");
        boot::stall(Duration::from_secs(5));
        return Status::NOT_FOUND;
    }
    let nomi: Vec<String> = voci.iter().map(|v| v.nome.clone()).collect();
    let mut schermo = boot::get_handle_for_protocol::<GraphicsOutput>().ok().and_then(apri::<GraphicsOutput>);
    let misura = schermo.as_ref().map(|g| g.current_mode_info().resolution());
    let tema = misura.and_then(|(_, h)| {
        let elenco: Vec<_> = voci.iter().map(|v| (v.nome.clone(), v.tipo)).collect();
        Theme::load(&mut volume, h, &elenco)
    });
    drop(volume);
    let mut pagina = misura.map(|(w, h)| ui::Canvas::new(w, h));

    let mut scelta = 0;
    loop {
        let grafica = match (&tema, &mut pagina, &mut schermo) {
            (Some(tema), Some(pagina), Some(schermo)) => {
                tema.draw(pagina, scelta, &nomi);
                pagina.show(schermo).is_ok()
            }
            _ => false,
        };
        if !grafica {
            testo(&voci, scelta);
        }
        let mut decimi = attesa.saturating_mul(10);
        let parti = loop {
            let tasto = system::with_stdin(|i| i.read_key()).ok().flatten();
            if tasto.is_some() {
                attesa = 0;
            }
            match tasto {
                Some(Key::Special(ScanCode::LEFT | ScanCode::UP)) => {
                    scelta = scelta.checked_sub(1).unwrap_or(voci.len() - 1);
                    break false;
                }
                Some(Key::Special(ScanCode::RIGHT | ScanCode::DOWN)) => {
                    scelta = (scelta + 1) % voci.len();
                    break false;
                }
                Some(Key::Printable(c)) => {
                    let c = char::from(c);
                    if c == '\r' || c == '\n' {
                        break true;
                    }
                    if let Some(n) = c.to_digit(10).map(|n| n as usize).filter(|n| (1..=voci.len()).contains(n)) {
                        scelta = n - 1;
                        break true;
                    }
                }
                _ => {}
            }
            boot::stall(Duration::from_millis(100));
            if attesa > 0 {
                decimi -= 1;
                if decimi == 0 {
                    attesa = 0;
                    break true;
                }
            }
        };
        if parti {
            let _ = system::with_stdout(|o| o.clear());
            if let Err(errore) = avvia(&voci[scelta].file) {
                println!("{}: {errore:?}\r\n{}", voci[scelta].nome, voci[scelta].file);
                boot::stall(Duration::from_secs(4));
            }
        }
    }
}
