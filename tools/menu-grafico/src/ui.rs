// SPDX-License-Identifier: GPL-2.0-or-later
//! La pagina in memoria su cui disegna `canopy`, mostrata poi tutta insieme con il GOP del firmware.
use alloc::{vec, vec::Vec};
use uefi::proto::console::gop::{BltOp, BltPixel, BltRegion, GraphicsOutput};

pub const TEXT: u32 = 0xff_ffff;

/// Immagini doppie sugli schermi molto fitti, come fa OpenCore con `UIScale`.
pub fn scale(height: usize) -> usize {
    if height >= 1440 { 2 } else { 1 }
}

pub struct Canvas {
    width: usize,
    height: usize,
    pixels: Vec<u32>,
}

impl Canvas {
    pub fn new(width: usize, height: usize) -> Self {
        Self { width, height, pixels: vec![0; width * height] }
    }

    pub fn device_size(&self) -> (usize, usize) {
        (self.width, self.height)
    }

    pub fn unit_scale(&self) -> usize {
        1
    }

    pub fn clear(&mut self, colour: u32) {
        self.pixels.fill(colour);
    }

    /// Disegna `source` (0xAARRGGBB con il colore già moltiplicato per la trasparenza) sopra la pagina.
    pub fn blit(&mut self, x: i64, y: i64, width: usize, height: usize, source: &[u32], opacity: u8) {
        if source.len() < width * height {
            return;
        }
        let opacity = u32::from(opacity);
        for row in 0..height {
            let ty = y + row as i64;
            if ty < 0 || ty >= self.height as i64 {
                continue;
            }
            for column in 0..width {
                let tx = x + column as i64;
                if tx < 0 || tx >= self.width as i64 {
                    continue;
                }
                let pixel = source[row * width + column];
                let through = 255 - (pixel >> 24) * opacity / 255;
                let target = &mut self.pixels[ty as usize * self.width + tx as usize];
                let mut out = 0;
                for shift in [0, 8, 16] {
                    let over = ((pixel >> shift) & 0xff) * opacity / 255;
                    let under = ((*target >> shift) & 0xff) * through / 255;
                    out |= (over + under).min(255) << shift;
                }
                *target = out;
            }
        }
    }

    /// `canopy` la chiama solo se il tema non ha il suo carattere: qui non ce n'è uno di riserva, restano le icone.
    pub fn text_centred(&mut self, _x: usize, _y: usize, _text: &str, _size: usize, _colour: u32) {}

    pub fn show(&self, gop: &mut GraphicsOutput) -> uefi::Result {
        let buffer: Vec<BltPixel> = self
            .pixels
            .iter()
            .map(|p| BltPixel::new((p >> 16) as u8, (p >> 8) as u8, *p as u8))
            .collect();
        gop.blt(BltOp::BufferToVideo {
            buffer: &buffer,
            src: BltRegion::Full,
            dest: (0, 0),
            dims: (self.width, self.height),
        })
    }
}
