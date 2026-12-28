shader_type spatial;
render_mode cull_disabled, depth_draw_opaque, diffuse_burley, specular_schlick_ggx;

uniform vec4 deep_color : source_color = vec4(0.015, 0.16, 0.25, 1.0);
uniform vec4 shallow_color : source_color = vec4(0.03, 0.34, 0.43, 1.0);
uniform vec4 foam_color : source_color = vec4(0.67, 0.91, 0.94, 1.0);
uniform float wave_height = 0.32;
uniform float wave_speed = 0.72;

varying vec2 ocean_position;
varying float crest_value;

float ocean_wave(vec2 point, float time_value) {
	float primary = sin(point.x * 0.29 + time_value * 1.05);
	float cross_wave = sin(point.y * 0.35 - time_value * 0.82);
	float diagonal = sin((point.x + point.y) * 0.19 + time_value * 1.27);
	float detail = sin((point.x * 0.73 - point.y * 0.41) + time_value * 1.7);
	return primary * 0.42 + cross_wave * 0.29 + diagonal * 0.21 + detail * 0.08;
}

void vertex() {
	ocean_position = VERTEX.xz;
	float time_value = TIME * wave_speed;
	float wave = ocean_wave(ocean_position, time_value);
	float sample_step = 0.09;
	float slope_x = ocean_wave(ocean_position + vec2(sample_step, 0.0), time_value) - wave;
	float slope_z = ocean_wave(ocean_position + vec2(0.0, sample_step), time_value) - wave;
	VERTEX.y += wave * wave_height;
	NORMAL = normalize(vec3(-slope_x * 4.0, sample_step, -slope_z * 4.0));
	crest_value = wave;
}

void fragment() {
	float moving_foam = smoothstep(0.48, 0.76, crest_value);
	float platform_distance = max(abs(ocean_position.x), abs(ocean_position.y));
	float shoreline_foam = 1.0 - smoothstep(0.0, 0.72, abs(platform_distance - 9.55));
	float foam_breakup = sin(ocean_position.x * 1.21 + TIME * 0.91) * sin(ocean_position.y * 1.47 - TIME * 0.73);
	float broken_shoreline = shoreline_foam * mix(0.18, 0.52, smoothstep(-0.55, 0.72, foam_breakup));
	float foam = clamp(moving_foam * 0.48 + broken_shoreline, 0.0, 1.0);
	float light_mix = clamp(crest_value * 0.36 + 0.52, 0.0, 1.0);
	vec3 water = mix(deep_color.rgb, shallow_color.rgb, light_mix);
	ALBEDO = mix(water, foam_color.rgb, foam * 0.38);
	ROUGHNESS = mix(0.20, 0.46, foam);
	METALLIC = 0.08;
	SPECULAR = 0.92;
	EMISSION = foam_color.rgb * foam * 0.028;
}
