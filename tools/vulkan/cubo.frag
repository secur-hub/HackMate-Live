#version 450
layout(set = 0, binding = 0) uniform sampler2D quadro;
layout(location = 0) in vec2 v_uv;
layout(location = 1) in vec3 v_colore;
layout(location = 0) out vec4 fuori;
void main() { fuori = vec4(v_colore, 1.0) * texture(quadro, v_uv); }
