shader_type spatial;
render_mode depth_draw_opaque, cull_back, diffuse_burley, specular_schlick_ggx;

uniform vec4 base_color : source_color = vec4(0.95, 0.08, 0.53, 1.0);
uniform vec4 secondary_color : source_color = vec4(0.93, 0.31, 0.65, 1.0);
uniform vec4 accent_color : source_color = vec4(0.45, 0.06, 0.28, 1.0);
uniform float roughness_value : hint_range(0.0, 1.0) = 0.84;
uniform float wave_amount : hint_range(0.0, 0.1) = 0.035;
uniform float wave_speed : hint_range(0.0, 5.0) = 2.05;

varying float soft_wave;
varying vec3 pattern_position;

void vertex() {
	pattern_position = VERTEX;
	float broad_wave = sin(TIME * wave_speed + VERTEX.x * 0.68 + VERTEX.z * 0.53);
	float small_wave = sin(TIME * wave_speed * 1.61 - VERTEX.x * 1.37 + VERTEX.z * 1.09);
	soft_wave = broad_wave * 0.66 + small_wave * 0.34;
	VERTEX += NORMAL * soft_wave * wave_amount;
	VERTEX.y += broad_wave * wave_amount * 0.16;
}

void fragment() {
	float long_marble = sin(pattern_position.x * 1.15 + pattern_position.z * 0.83 + sin(pattern_position.z * 1.7) * 0.9);
	float small_marble = sin(pattern_position.x * 2.75 - pattern_position.z * 2.10 + soft_wave * 0.8);
	float light_mask = smoothstep(-0.35, 0.72, long_marble) * 0.62;
	float dark_mask = smoothstep(0.36, 0.94, small_marble) * (1.0 - light_mask * 0.55);
	vec3 skin_color = mix(base_color.rgb, secondary_color.rgb, light_mask);
	skin_color = mix(skin_color, accent_color.rgb, dark_mask * 0.48);
	float soft_light = 0.91 + soft_wave * 0.055;
	ALBEDO = skin_color * soft_light;
	ROUGHNESS = roughness_value;
	METALLIC = 0.0;
	SPECULAR = 0.12;
	RIM = 0.07;
	RIM_TINT = 0.22;
	EMISSION = skin_color * 0.003;
}
