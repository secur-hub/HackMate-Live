// SPDX-License-Identifier: GPL-2.0-or-later AND BSD-3-Clause
//
// Preso da UnixWrap NextGen, crates/stela-boot/src/canopy.rs, commit 64368573dc3a82b8981f0d38cf4d2d27508f94df
// (https://github.com/ShadowDevs0x1/UnixWrap-NextGen, GPL-2.0-or-later). Segue OpenCanopy di OpenCorePkg, BSD-3-Clause,
// Copyright (c) 2018-2019 Download-Fritz e Acidanthera: testo della licenza in LICENZE.md.
// Modificato per HackMate-Live il 23/12/2026: cartella e nome del file di configurazione, e icona del
// disco quando il tema non ha quella chiesta.
//! The startup menu in OpenCanopy's look: a row of 144-unit entries with
//! icons and labels over a background, the chosen one in a "Selected"
//! frame with the "Selector" button under it, and scroll arrows when the
//! entries do not fit.
//!
//! Layout constants, resource names and the label renderer follow
//! OpenCorePkg's `Platform/OpenCanopy` (`GuiApp.h`, `Views/BootPicker.c`,
//! `BitmapFont.c`, `Images.c`), BSD-3-Clause, Copyright (c) 2018-2019
//! Download-Fritz and Acidanthera, ported to Rust here. The resources are
//! OpenCore's own: `Resources\Image\<theme>\<Name>.icns` (PNG records
//! `ic07` for scale 1 and `ic13` for scale 2) and
//! `Resources\Font\Font_<scale>x.png` with its `.bin` (an AngelCode BMFont
//! binary), read from the boot volume.
//!
//! `\EFI\hml-menu\menu.cfg` may name where they are:
//!
//! ```text
//! root=\EFI\hml-menu\Resources
//! theme=Acidanthera\GoldenGate
//! ```
//!
//! Without the textures [`Theme::load`] gives `None` and the menu keeps its
//! own look. What is not ported: pointer input, animations, the password
//! page, the Shut Down and Restart buttons, label scrolling (a label wider
//! than its entry is cut), the old `it32`/`t8mk` icon records and the
//! pre-rendered `.lbl` labels (labels come from the font).
use crate::ui::{self, Canvas};
use alloc::{format, string::String, vec, vec::Vec};
use miniz_oxide::inflate::decompress_to_vec_zlib_with_limit;
use uefi::{
    CString16,
    fs::{FileSystem, PathBuf},
};

/// `BOOT_ENTRY_DIMENSION`: an entry's width, and its icon's frame.
const ENTRY: usize = 144;
/// `BOOT_ENTRY_SPACE`.
const ENTRY_SPACE: usize = 8;
const LABEL_SPACE: usize = 4;
const LABEL_HEIGHT: usize = 12;
const LABEL_TEXT_OFFSET: usize = 2;
const ENTRY_HEIGHT: usize = ENTRY + LABEL_SPACE + LABEL_HEIGHT;
/// `BOOT_SELECTOR_BUTTON_SPACE`: between the Selected frame and the button.
const SELECTOR_BUTTON_SPACE: usize = LABEL_SPACE + LABEL_HEIGHT + 3;
/// `BOOT_ENTRY_ICON_SPACE` with a 128-unit icon in a 144-unit frame.
const ICON_SPACE: usize = 8;
/// `BOOT_SCROLL_BUTTON_DIMENSION` (scaled) and `BOOT_SCROLL_BUTTON_SPACE`
/// (not scaled).
const SCROLL: usize = 40;
const SCROLL_SPACE: usize = 40;

const DEFAULT_ROOT: &str = "\\EFI\\hml-menu\\Resources";
const DEFAULT_THEME: &str = "Acidanthera\\GoldenGate";
const CONFIG: &str = "\\EFI\\hml-menu\\menu.cfg";

/// What an entry's icon is, as OpenCore's flavours name it.
#[derive(Clone, Copy, PartialEq, Eq)]
pub(crate) enum Flavour {
    Apple,
    Windows,
    Other,
}

impl Flavour {
    fn file(self) -> &'static str {
        match self {
            Self::Apple => "Apple",
            Self::Windows => "Windows",
            Self::Other => "HardDrive",
        }
    }
}

/// Premultiplied `0xAARRGGBB` pixels, row by row.
pub(crate) struct Image {
    w: usize,
    h: usize,
    px: Vec<u32>,
}

fn be32(b: &[u8]) -> u32 {
    u32::from_be_bytes([b[0], b[1], b[2], b[3]])
}

fn u16le(b: &[u8]) -> u16 {
    u16::from_le_bytes([b[0], b[1]])
}

fn u32le(b: &[u8]) -> u32 {
    u32::from_le_bytes([b[0], b[1], b[2], b[3]])
}

fn paeth(a: u8, b: u8, c: u8) -> u8 {
    let (ia, ib, ic) = (i32::from(a), i32::from(b), i32::from(c));
    let p = ia + ib - ic;
    let (pa, pb, pc) = ((p - ia).abs(), (p - ib).abs(), (p - ic).abs());
    if pa <= pb && pa <= pc {
        a
    } else if pb <= pc {
        b
    } else {
        c
    }
}

fn premultiply(channel: u8, alpha: u8) -> u32 {
    u32::from(channel) * u32::from(alpha) / 255
}

/// A PNG of 8 bits a channel, not interlaced, as `GuiPngToImage` takes it,
/// with its colour premultiplied by alpha when `premultiplied`.
fn decode_png(data: &[u8], premultiplied: bool) -> Option<Image> {
    const SIGNATURE: [u8; 8] = [0x89, b'P', b'N', b'G', 0x0d, 0x0a, 0x1a, 0x0a];
    if data.len() < 8 || data[..8] != SIGNATURE {
        return None;
    }
    let (mut w, mut h, mut depth, mut kind, mut interlace) = (0usize, 0usize, 0u8, 0u8, 0u8);
    let mut idat: Vec<u8> = Vec::new();
    let mut palette: Vec<u8> = Vec::new();
    let mut trns: Vec<u8> = Vec::new();
    let mut pos = 8usize;
    while pos + 8 <= data.len() {
        let len = be32(&data[pos..]) as usize;
        let chunk = &data[pos + 4..pos + 8];
        let start = pos + 8;
        let end = start.checked_add(len)?;
        if end.checked_add(4)? > data.len() {
            return None;
        }
        let body = &data[start..end];
        if chunk == b"IHDR" {
            if body.len() < 13 {
                return None;
            }
            w = be32(body) as usize;
            h = be32(&body[4..]) as usize;
            depth = body[8];
            kind = body[9];
            interlace = body[12];
        } else if chunk == b"PLTE" {
            palette = body.to_vec();
        } else if chunk == b"tRNS" {
            trns = body.to_vec();
        } else if chunk == b"IDAT" {
            idat.extend_from_slice(body);
        } else if chunk == b"IEND" {
            break;
        }
        pos = end + 4;
    }
    if depth != 8 || interlace != 0 || w == 0 || h == 0 || w > 16384 || h > 16384 {
        return None;
    }
    if w * h > 64 * 1024 * 1024 {
        return None;
    }
    let channels = match kind {
        0 | 3 => 1,
        2 => 3,
        4 => 2,
        6 => 4,
        _ => return None,
    };
    let stride = w * channels;
    let raw = decompress_to_vec_zlib_with_limit(&idat, h * (stride + 1)).ok()?;
    if raw.len() < h * (stride + 1) {
        return None;
    }
    let mut img = vec![0u8; h * stride];
    for y in 0..h {
        let filter = raw[y * (stride + 1)];
        let src = &raw[y * (stride + 1) + 1..(y + 1) * (stride + 1)];
        for x in 0..stride {
            let a = if x >= channels {
                img[y * stride + x - channels]
            } else {
                0
            };
            let b = if y > 0 { img[(y - 1) * stride + x] } else { 0 };
            let c = if x >= channels && y > 0 {
                img[(y - 1) * stride + x - channels]
            } else {
                0
            };
            let value = match filter {
                0 => src[x],
                1 => src[x].wrapping_add(a),
                2 => src[x].wrapping_add(b),
                3 => src[x].wrapping_add(((u16::from(a) + u16::from(b)) / 2) as u8),
                4 => src[x].wrapping_add(paeth(a, b, c)),
                _ => return None,
            };
            img[y * stride + x] = value;
        }
    }
    let mut px = Vec::with_capacity(w * h);
    for i in 0..w * h {
        let (r, g, b, a) = match kind {
            0 => (img[i], img[i], img[i], 255),
            2 => (img[3 * i], img[3 * i + 1], img[3 * i + 2], 255),
            3 => {
                let index = usize::from(img[i]);
                let rgb = palette.get(index * 3..index * 3 + 3)?;
                (rgb[0], rgb[1], rgb[2], trns.get(index).copied().unwrap_or(255))
            }
            4 => (img[2 * i], img[2 * i], img[2 * i], img[2 * i + 1]),
            _ => (img[4 * i], img[4 * i + 1], img[4 * i + 2], img[4 * i + 3]),
        };
        let (r, g, b) = if premultiplied {
            (premultiply(r, a), premultiply(g, a), premultiply(b, a))
        } else {
            (u32::from(r), u32::from(g), u32::from(b))
        };
        px.push((u32::from(a) << 24) | (r << 16) | (g << 8) | b);
    }
    Some(Image { w, h, px })
}

/// The PNG record of an `.icns` for `scale` (`ic07` at 1, `ic13` at 2), as
/// `GuiIcnsToImageIcon` picks it.
fn icns(data: &[u8], scale: usize) -> Option<Image> {
    if data.len() < 16 || data[..4] != *b"icns" || be32(&data[4..]) as usize != data.len() {
        return None;
    }
    let want: &[u8; 4] = if scale == 2 { b"ic13" } else { b"ic07" };
    let mut offset = 8usize;
    while offset + 8 <= data.len() {
        let len = be32(&data[offset + 4..]) as usize;
        if len < 8 || offset + len > data.len() {
            return None;
        }
        if data[offset..offset + 4] == want[..] {
            return decode_png(&data[offset + 8..offset + len], true);
        }
        offset += len;
    }
    None
}

/// `image` in the middle of a `side` square, as an entry's icon sits in
/// its frame.
fn centred(icon: Image, side: usize) -> Image {
    if icon.w > side || icon.h > side {
        return icon;
    }
    let (ox, oy) = ((side - icon.w) / 2, (side - icon.h) / 2);
    let mut px = vec![0u32; side * side];
    for y in 0..icon.h {
        let to = (oy + y) * side + ox;
        px[to..to + icon.w].copy_from_slice(&icon.px[y * icon.w..(y + 1) * icon.w]);
    }
    Image {
        w: side,
        h: side,
        px,
    }
}

/// `image` with the columns past `width` cut off.
fn cropped(image: Image, width: usize) -> Image {
    if image.w <= width {
        return image;
    }
    let mut px = Vec::with_capacity(width * image.h);
    for y in 0..image.h {
        px.extend_from_slice(&image.px[y * image.w..y * image.w + width]);
    }
    Image {
        w: width,
        h: image.h,
        px,
    }
}

/// A plain square for an entry whose icon file is missing.
fn placeholder(side: usize) -> Image {
    let margin = side / 9;
    let mut px = vec![0u32; side * side];
    for y in margin..side - margin {
        px[y * side + margin..y * side + side - margin].fill(0xff8e_9097);
    }
    Image {
        w: side,
        h: side,
        px,
    }
}

fn read(volume: &mut FileSystem, path: &str) -> Option<Vec<u8>> {
    let path = CString16::try_from(path).map(PathBuf::from).ok()?;
    volume.read(&path).ok()
}

/// Where the resources are: `root` and `theme`, from `menu.cfg` or the
/// defaults.
fn settings(volume: &mut FileSystem) -> (String, String) {
    let mut root = String::from(DEFAULT_ROOT);
    let mut theme = String::from(DEFAULT_THEME);
    if let Some(text) = read(volume, CONFIG).and_then(|data| String::from_utf8(data).ok()) {
        for line in text.lines() {
            let line = line.trim();
            if let Some(value) = line.strip_prefix("root=") {
                root = String::from(value.trim());
            } else if let Some(value) = line.strip_prefix("theme=") {
                theme = String::from(value.trim());
            }
        }
    }
    (root.replace('/', "\\"), theme.replace('/', "\\"))
}

fn icon(
    volume: &mut FileSystem,
    root: &str,
    theme: &str,
    name: &str,
    scale: usize,
) -> Option<Image> {
    let data = read(volume, &format!("{root}\\Image\\{theme}\\{name}.icns"))?;
    icns(&data, scale)
}

struct Glyph {
    id: u32,
    x: usize,
    y: usize,
    w: usize,
    h: usize,
    xo: i32,
    yo: i32,
    adv: i32,
}

/// OpenCanopy's label font: a BMFont binary and its glyph sheet.
struct Font {
    image: Image,
    glyphs: Vec<Glyph>,
    kerning: Vec<(u32, u32, i32)>,
    height: usize,
}

fn parse_bmf(data: &[u8]) -> Option<(Vec<Glyph>, Vec<(u32, u32, i32)>, usize)> {
    if data.len() < 4 || data[..3] != *b"BMF" {
        return None;
    }
    let mut glyphs = Vec::new();
    let mut kerning = Vec::new();
    let mut height = 0usize;
    let mut pos = 4usize;
    while pos + 5 <= data.len() {
        let id = data[pos];
        let size = u32le(&data[pos + 1..]) as usize;
        let start = pos + 5;
        let end = start.checked_add(size)?;
        if end > data.len() {
            return None;
        }
        let block = &data[start..end];
        match id {
            2 => {
                if block.len() < 2 {
                    return None;
                }
                height = usize::from(u16le(block));
            }
            4 => {
                for c in block.chunks_exact(20) {
                    glyphs.push(Glyph {
                        id: u32le(c),
                        x: usize::from(u16le(&c[4..])),
                        y: usize::from(u16le(&c[6..])),
                        w: usize::from(u16le(&c[8..])),
                        h: usize::from(u16le(&c[10..])),
                        xo: i32::from(u16le(&c[12..]) as i16),
                        yo: i32::from(u16le(&c[14..]) as i16),
                        adv: i32::from(u16le(&c[16..]) as i16),
                    });
                }
            }
            5 => {
                for c in block.chunks_exact(10) {
                    kerning.push((u32le(c), u32le(&c[4..]), i32::from(u16le(&c[8..]) as i16)));
                }
            }
            _ => {}
        }
        pos = end;
    }
    if glyphs.is_empty() || height == 0 {
        return None;
    }
    Some((glyphs, kerning, height))
}

impl Font {
    fn load(volume: &mut FileSystem, root: &str, scale: usize) -> Option<Self> {
        let png = read(volume, &format!("{root}\\Font\\Font_{scale}x.png"))?;
        let bin = read(volume, &format!("{root}\\Font\\Font_{scale}x.bin"))?;
        let image = decode_png(&png, false)?;
        let (glyphs, kerning, height) = parse_bmf(&bin)?;
        Some(Self {
            image,
            glyphs,
            kerning,
            height,
        })
    }

    fn glyph(&self, id: u32) -> Option<&Glyph> {
        self.glyphs.iter().find(|glyph| glyph.id == id)
    }

    fn kern(&self, first: u32, second: u32) -> i32 {
        self.kerning
            .iter()
            .find(|pair| pair.0 == first && pair.1 == second)
            .map_or(0, |pair| pair.2)
    }

    /// `text` in white, as `GuiGetLabel` draws it: `LABEL_TEXT_OFFSET`
    /// units in from the top and left, advancing by each glyph's width and
    /// the pair's kerning. The sheet's red channel is the coverage, as the
    /// font from dpFontBaker has only grey.
    fn label(&self, text: &str, scale: usize) -> Option<Image> {
        let offset = (LABEL_TEXT_OFFSET * scale) as i32;
        let mut chars: Vec<&Glyph> = Vec::new();
        for c in text.chars() {
            if let Some(glyph) = self.glyph(c as u32) {
                chars.push(glyph);
            }
        }
        let first = *chars.first()?;
        let last = *chars.last()?;
        let mut width = offset + first.adv;
        for i in 1..chars.len() {
            width += chars[i].adv + self.kern(chars[i - 1].id, chars[i].id);
        }
        width += last.xo + last.w as i32 - last.adv;
        if width <= 0 || width > 65535 {
            return None;
        }
        let width = width as usize;
        let height = LABEL_TEXT_OFFSET * scale + self.height;
        let mut buffer = vec![0u32; width * height];
        let mut target_x = (2 * scale) as i32;
        let mut initial_x = -first.xo;
        let mut initial_width = first.xo;
        for (i, glyph) in chars.iter().enumerate() {
            let top = (glyph.yo + offset).max(0) as usize;
            for row in 0..glyph.h {
                let dy = top + row;
                let sy = glyph.y + row;
                if dy >= height || sy >= self.image.h {
                    break;
                }
                for column in 0..(glyph.w as i32 + initial_width).max(0) {
                    let dx = target_x + glyph.xo + initial_x + column;
                    let sx = glyph.x as i32 + initial_x + column;
                    if dx < 0 || dx as usize >= width || sx < 0 || sx as usize >= self.image.w {
                        continue;
                    }
                    let pixel = self.image.px[sy * self.image.w + sx as usize];
                    let coverage = (pixel >> 16) & 0xff;
                    if coverage == 0 {
                        continue;
                    }
                    let dst = &mut buffer[dy * width + dx as usize];
                    let inverse = 255 - coverage;
                    let mut out = 0u32;
                    for shift in [0u32, 8, 16, 24] {
                        let back = (*dst >> shift) & 0xff;
                        out |= (coverage + back * inverse / 255).min(255) << shift;
                    }
                    *dst = out;
                }
            }
            target_x += glyph.adv;
            if let Some(next) = chars.get(i + 1) {
                target_x += self.kern(glyph.id, next.id);
            }
            initial_x = 0;
            initial_width = 0;
        }
        Some(Image {
            w: width,
            h: height,
            px: buffer,
        })
    }
}

struct Art {
    icon: Image,
    label: Option<Image>,
}

/// The textures of one theme at one scale, and the entries' icons and
/// labels made from them.
pub(crate) struct Theme {
    scale: usize,
    background: Option<Image>,
    selected: Image,
    selector: Image,
    left: Option<Image>,
    right: Option<Image>,
    font: bool,
    arts: Vec<Art>,
}

impl Theme {
    /// The theme on `volume` for a screen `height` pixels high and `entries`
    /// (name and flavour), or `None` when its textures are not there.
    pub(crate) fn load(
        volume: &mut FileSystem,
        height: usize,
        entries: &[(String, Flavour)],
    ) -> Option<Self> {
        let (root, theme) = settings(volume);
        let scales: &[usize] = if ui::scale(height) >= 2 {
            &[2, 1]
        } else {
            &[1]
        };
        for &scale in scales {
            let Some(selected) = icon(volume, &root, &theme, "Selected", scale) else {
                continue;
            };
            let Some(selector) = icon(volume, &root, &theme, "Selector", scale) else {
                continue;
            };
            let font = Font::load(volume, &root, scale);
            let mut arts = Vec::new();
            for (name, flavour) in entries {
                // An icon named after the entry wins over its flavour's.
                let custom: String = name.chars().filter(char::is_ascii_alphanumeric).collect();
                let mut image = None;
                if !custom.is_empty() {
                    image = icon(volume, &root, &theme, &custom, scale);
                }
                if image.is_none() {
                    image = icon(volume, &root, &theme, flavour.file(), scale);
                }
                // HackMate-Live: il tema può non avere «Apple»; anche OpenCanopy ripiega sul disco.
                if image.is_none() {
                    image = icon(volume, &root, &theme, Flavour::Other.file(), scale);
                }
                let art_icon = match image {
                    Some(image) => centred(image, ENTRY * scale),
                    None => placeholder(ENTRY * scale),
                };
                // A label wider than its entry is cut at the entry's edge.
                let label = font
                    .as_ref()
                    .and_then(|font| font.label(name, scale))
                    .map(|label| cropped(label, ENTRY * scale));
                arts.push(Art {
                    icon: art_icon,
                    label,
                });
            }
            return Some(Self {
                scale,
                background: icon(volume, &root, &theme, "Background", scale),
                selected,
                selector,
                left: icon(volume, &root, &theme, "Left", scale),
                right: icon(volume, &root, &theme, "Right", scale),
                font: font.is_some(),
                arts,
            });
        }
        None
    }

    /// The whole page: the background, then the entries in a row centred on
    /// the screen with `selected` in its frame.
    pub(crate) fn draw(&self, canvas: &mut Canvas, selected: usize, names: &[String]) {
        let (w, h) = canvas.device_size();
        let s = self.scale;
        canvas.clear(0x00_0000);
        if let Some(back) = &self.background {
            let x = (w as i64 - back.w as i64) / 2;
            let y = (h as i64 - back.h as i64) / 2;
            canvas.blit(x, y, back.w, back.h, &back.px, 255);
        }
        let count = self.arts.len();
        if count == 0 {
            return;
        }
        let scroll = SCROLL * s;
        let gap = ENTRY_SPACE * s;
        let cell = (ENTRY + ENTRY_SPACE) * s;
        // `ContainerMaxWidth` less `ContainerWidthDelta`: whole entries only.
        let max = w.saturating_sub(2 * scroll + 4 * SCROLL_SPACE);
        let container = max.saturating_sub((max + gap) % cell);
        let fits = ((container + gap) / cell).max(1);
        let first = selected
            .saturating_sub(fits - 1)
            .min(count.saturating_sub(fits));
        let shown = count.saturating_sub(first).min(fits);
        let top = h.saturating_sub((ENTRY_HEIGHT + ICON_SPACE) * s) / 2;
        let row = (shown * cell).saturating_sub(gap);
        let left = if count <= fits {
            w.saturating_sub(row) / 2
        } else {
            w.saturating_sub(container) / 2
        };
        let arrow_y = (h as i64 - scroll as i64) / 2;
        if first > 0
            && let Some(arrow) = &self.left
        {
            let x = SCROLL_SPACE as i64 + (scroll as i64 - arrow.w as i64) / 2;
            let y = arrow_y + (scroll as i64 - arrow.h as i64) / 2;
            canvas.blit(x, y, arrow.w, arrow.h, &arrow.px, 255);
        }
        if first + shown < count
            && let Some(arrow) = &self.right
        {
            let x = w.saturating_sub(scroll + SCROLL_SPACE) as i64
                + (scroll as i64 - arrow.w as i64) / 2;
            let y = arrow_y + (scroll as i64 - arrow.h as i64) / 2;
            canvas.blit(x, y, arrow.w, arrow.h, &arrow.px, 255);
        }
        for slot in 0..shown {
            let index = first + slot;
            let art = &self.arts[index];
            let x = (left + slot * cell) as i64;
            let y = top as i64;
            if index == selected {
                let frame = &self.selected;
                canvas.blit(x, y, frame.w, frame.h, &frame.px, 255);
            }
            canvas.blit(x, y, art.icon.w, art.icon.h, &art.icon.px, 255);
            let entry_width = (ENTRY * s) as i64;
            let label_y = y + (ENTRY_HEIGHT * s) as i64;
            match &art.label {
                Some(label) => {
                    let lx = x + (entry_width - label.w as i64) / 2;
                    let ly = label_y - label.h as i64;
                    canvas.blit(lx, ly, label.w, label.h, &label.px, 255);
                }
                None if !self.font => {
                    if let Some(name) = names.get(index) {
                        let unit = canvas.unit_scale() as i64;
                        let middle = ((x + entry_width / 2) / unit).max(0) as usize;
                        let text_y = ((label_y / unit).max(0) as usize).saturating_sub(12);
                        canvas.text_centred(middle, text_y, name, 1, ui::TEXT);
                    }
                }
                None => {}
            }
            if index == selected {
                let frame = &self.selected;
                let button = &self.selector;
                let bx = x + (frame.w as i64 - button.w as i64) / 2;
                let by = y + frame.h as i64 + (SELECTOR_BUTTON_SPACE * s) as i64;
                canvas.blit(bx, by, button.w, button.h, &button.px, 255);
            }
        }
    }
}
