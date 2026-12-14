#version 300 es
// Lifts muted colors more than vivid ones, so pastel themes pop without neon accents.
precision highp float;

in vec2 v_texcoord;
uniform sampler2D tex;
out vec4 fragColor;

void main() {
    vec4 color = texture(tex, v_texcoord);
    float luma = dot(color.rgb, vec3(0.2126, 0.7152, 0.0722));
    float saturation = max(max(color.r, color.g), color.b) - min(min(color.r, color.g), color.b);
    float boost = 0.18 * (1.0 - saturation);
    fragColor = vec4(clamp(mix(vec3(luma), color.rgb, 1.0 + boost), 0.0, 1.0), color.a);
}
