#!/bin/bash
# Prova le stesse librerie su Linux con lo stesso Wine 11.23 (pacchetti di WineHQ), dove la grafica la fa il processore:
# sui Mac di GitHub Direct3D non parte. Quattro motori: prima e dopo, con OpenGL pieno e con OpenGL 4.1 come sul Mac.
#   prova-linux.sh PEZZI PROGRAMMI REGISTRI
set -euo pipefail
pezzi=$(cd "$1" && pwd); prog=$(cd "$2" && pwd); mkdir -p "$3"; reg=$(cd "$3" && pwd); W=$(mktemp -d)
cp -a /opt/wine-devel "$W/prima"; cp -a /opt/wine-devel "$W/dopo"
for c in x86_64 i386; do
    d=$(dirname "$(find "$W/dopo" -path "*$c-windows/d3d11.dll" | head -1)"); echo "$c: ${d#"$W/"}"
    for f in "$pezzi/lib/wine/$c-windows"/*.dll "$pezzi/wined3d/lib/wine/$c-windows"/*.dll; do cp --remove-destination "$f" "$d/"; done
done
# Un file firmato da un certificato di prova nostro, creato qui: serve solo alla prova 23.
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj '/CN=Prova HackMate' -addext extendedKeyUsage=codeSigning -keyout "$W/k.pem" -out "$W/c.pem" 2> /dev/null
osslsigncode sign -certs "$W/c.pem" -key "$W/k.pem" -h sha256 -in "$prog/prove64.exe" -out "$W/firmato.exe" > /dev/null
export HM_FIRMATO="Z:${W//\//\\}\\firmato.exe" WINEDEBUG=err+all,fixme-all WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml='
export LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe
# Quello che OpenGL 4.1 del Mac non ha: tutto ciò che è entrato in OpenGL dalla 4.2 in poi.
togli=
for e in EXT_shader_integer_mix EXT_polygon_offset_clamp ARB_polygon_offset_clamp ARB_compute_shader ARB_shader_image_load_store ARB_shader_image_size \
    ARB_shader_atomic_counters ARB_shader_storage_buffer_object ARB_clip_control ARB_buffer_storage ARB_texture_storage ARB_texture_storage_multisample \
    ARB_debug_output KHR_debug ARB_copy_image ARB_clear_texture ARB_clear_buffer_object ARB_texture_view ARB_multi_bind ARB_base_instance \
    ARB_vertex_attrib_binding ARB_internalformat_query2 ARB_texture_compression_bptc ARB_derivative_control ARB_cull_distance ARB_shading_language_packing \
    ARB_shading_language_420pack ARB_conservative_depth ARB_invalidate_subdata ARB_texture_query_levels ARB_framebuffer_no_attachments \
    ARB_program_interface_query ARB_stencil_texturing ARB_texture_buffer_range ARB_query_buffer_object ARB_texture_barrier ARB_texture_filter_anisotropic \
    ARB_pipeline_statistics_query ARB_shader_texture_image_samples ARB_texture_mirror_clamp_to_edge ARB_transform_feedback_instanced \
    ARB_map_buffer_alignment ARB_direct_state_access ARB_enhanced_layouts ARB_query_buffer_object ARB_shader_group_vote ARB_gl_spirv; do togli+=" -GL_$e"; done
una() { # motore nome
    local w="$W/$1/bin/wine"; [ -x "$w" ] || w="$W/$1/bin/wine64"
    export WINEPREFIX="$W/pfx-$2"; mkdir "$WINEPREFIX"
    [[ $2 != *-gl41 ]] || export MESA_GL_VERSION_OVERRIDE=4.1 MESA_GLSL_VERSION_OVERRIDE=410 MESA_EXTENSION_OVERRIDE="${togli# }"
    "$w" wineboot -i > "$reg/$2-avvio.log" 2>&1 < /dev/null; "$W/$1/bin/wineserver" -w
    for b in 64 32; do "$w" "$prog/prove$b.exe" > "$reg/$2-$b.txt" 2> "$reg/$2-$b.log" < /dev/null || true; done
    "$W/$1/bin/wineserver" -k || true
}
for n in prima dopo prima-gl41 dopo-gl41; do una "${n%-gl41}" $n & done; wait
for n in prima dopo prima-gl41 dopo-gl41; do echo "== $n"; tr -d '\r' < "$reg/$n-64.txt"; done
