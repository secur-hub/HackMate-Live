#version 450
layout(push_constant) uniform P { mat4 m; } p;
layout(location = 0) in vec3 posto;
layout(location = 1) in vec2 uv;
layout(location = 2) in vec3 colore;
layout(location = 0) out vec2 v_uv;
layout(location = 1) out vec3 v_colore;
void main() { gl_Position = p.m * vec4(posto, 1.0); v_uv = uv; v_colore = colore; }
