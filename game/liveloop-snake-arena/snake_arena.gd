extends Node3D
## LiveLoop Snake Arena — owned 3D presentation layer.
##
## The route is the same safety concept as the Python robot: every board cell is
## visited exactly once and the head remains ordered before the tail.

const WATER_SHADER := preload("res://ocean.gdshader")
const SNAKE_SHADER := preload("res://snake_matte.gdshader")
const ROCK_SCENES := [
	preload("res://assets/rocks/rock_largeA.glb"),
	preload("res://assets/rocks/rock_largeB.glb"),
	preload("res://assets/rocks/rock_largeC.glb"),
	preload("res://assets/rocks/rock_largeD.glb"),
	preload("res://assets/rocks/rock_tallA.glb"),
	preload("res://assets/rocks/rock_tallB.glb"),
]

const BOARD_SIZE := 16
const CELL_SIZE := 1.0
const INITIAL_LENGTH := 12
const INITIAL_APPLE_COUNT := 12
const INITIAL_APPLE_CELLS := [
	Vector2i(14, 8), Vector2i(14, 6), Vector2i(12, 6), Vector2i(10, 6),
	Vector2i(8, 6), Vector2i(6, 6), Vector2i(4, 6), Vector2i(2, 6),
	Vector2i(2, 3), Vector2i(5, 3), Vector2i(8, 3), Vector2i(11, 3),
]
const MOVE_INTERVAL := 0.105

const FLOOR_COLOR := Color("#26351f")
const TILE_A := Color("#4f9639")
const TILE_B := Color("#3f8230")
const SNAKE_COLOR := Color("#c31570")
const SNAKE_SECONDARY_COLOR := Color("#ee4fa5")
const SNAKE_ACCENT_COLOR := Color("#741047")
const SNAKE_HEAD_COLOR := SNAKE_COLOR
const APPLE_COLOR := Color("#ff174f")
const INVALID_CELL := Vector2i(-1, -1)
const CAMERA_OFFSET := Vector3(0, 19.0, 16.0)
const CAMERA_FOLLOW_STRENGTH := 0.30

var rng := RandomNumberGenerator.new()
var graph: Dictionary = {}
var route: Array[Vector2i] = []
var route_indexes: Dictionary = {}
var body: Array[Vector2i] = []
var apples: Array[Vector2i] = []
var apple_kinds: Dictionary = {}
var body_nodes: Array[Node3D] = []
var collectible_nodes: Array[Node3D] = []
var head_node: MeshInstance3D
var snake_inner_node: MeshInstance3D
var snake_shadow_node: MeshInstance3D
var move_elapsed := 0.0
var total_ticks := 0
var apples_eaten := 0
var score := 0
var strategy_index := 0
var strategy_ticks := 0
var strategies := ["CAÇA DIRETA", "ENROLAMENTO DENSO", "FINTA SEGURA", "EXPLORAÇÃO"]
var score_label: Label
var camera: Camera3D
var camera_focus := Vector3.ZERO
var camera_motion_time := 0.0
var external_paused := false
var simulation_running := true
var last_external_action := "run"
var gifted_apple_budget := 0
var completion_restart_timer := -1.0
var growth_progress := 0.0


func _ready() -> void:
	rng.seed = Time.get_ticks_usec()
	route = _build_organic_route()
	for index in route.size():
		route_indexes[route[index]] = index
	_reset_small_body()
	_build_world()
	_build_hud()
	_seed_collectibles()
	_render_snake()


func _process(delta: float) -> void:
	camera_motion_time += delta
	_update_camera(delta)
	_update_apple_animation()
	if completion_restart_timer >= 0.0:
		completion_restart_timer -= delta
		if completion_restart_timer <= 0.0:
			restart_arena()
		return
	if external_paused or not simulation_running:
		return
	move_elapsed += delta
	if move_elapsed < MOVE_INTERVAL:
		return
	move_elapsed = 0.0
	_step_robot()


func _unhandled_key_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and event.keycode == KEY_F12:
		_save_preview_capture()


func _save_preview_capture() -> void:
	await RenderingServer.frame_post_draw
	var preview_path := OS.get_user_data_dir().path_join("liveloop-preview.png")
	get_viewport().get_texture().get_image().save_png(preview_path)


func _step_robot() -> void:
	if body.is_empty():
		return
	var next_cell := _choose_next_cell()
	if next_cell == INVALID_CELL:
		return
	var apple_index := apples.find(next_cell)
	var eats_apple := apple_index >= 0
	var apple_kind := str(apple_kinds.get(next_cell, "idle"))
	var grows := false
	if eats_apple:
		growth_progress += _apple_growth_amount(apple_kind)
		if growth_progress >= 1.0:
			growth_progress -= 1.0
			grows = true
	body.push_front(next_cell)
	if not grows:
		body.pop_back()
	if eats_apple:
		apples.remove_at(apple_index)
		apple_kinds.erase(next_cell)
		apples_eaten += 1
		score += 50
		if apple_kind == "gift":
			gifted_apple_budget = maxi(0, gifted_apple_budget - 1)
	total_ticks += 1
	var fill_ratio := float(body.size()) / float(BOARD_SIZE * BOARD_SIZE)
	strategy_index = 0 if fill_ratio < 0.42 else (2 if fill_ratio < 0.70 else 1)
	_ensure_apples()
	_render_snake()
	_update_hud()
	if body.size() >= route.size():
		completion_restart_timer = 1.8


func _choose_next_cell() -> Vector2i:
	# Small snakes hunt directly. As the board fills, the same shortest-path
	# target remains the priority, but every step must preserve a route to the
	# moving tail. Dense coiling therefore appears only when space becomes tight.
	var path := _shortest_path_to_closest_apple()
	if path.size() >= 2:
		var direct_step: Vector2i = path[1]
		var kind := str(apple_kinds.get(direct_step, "idle"))
		var will_grow := apples.has(direct_step) and growth_progress + _apple_growth_amount(kind) >= 1.0
		if _is_safe_move(direct_step, will_grow):
			return direct_step
	var head_index: int = int(route_indexes.get(body[0], 0))
	var cycle_step: Vector2i = route[(head_index + 1) % route.size()]
	if _is_safe_move(cycle_step, false):
		return cycle_step
	return _safest_available_neighbor()


func _shortest_path_to_closest_apple() -> Array[Vector2i]:
	var empty: Array[Vector2i] = []
	if apples.is_empty() or body.is_empty():
		return empty
	var start := body[0]
	var queue: Array[Vector2i] = [start]
	var parents: Dictionary = {start: INVALID_CELL}
	var blocked: Dictionary = {}
	for index in range(1, body.size() - 1):
		blocked[body[index]] = true
	var target := INVALID_CELL
	var preferred_direction := body[0] - body[1] if body.size() > 1 else Vector2i.RIGHT
	while not queue.is_empty():
		var current: Vector2i = queue.pop_front()
		if current != start and apples.has(current):
			target = current
			break
		for neighbor in _ordered_board_neighbors(current, preferred_direction):
			if parents.has(neighbor) or blocked.has(neighbor):
				continue
			parents[neighbor] = current
			queue.append(neighbor)
	if target == INVALID_CELL:
		return empty
	var path: Array[Vector2i] = []
	var cursor := target
	while cursor != INVALID_CELL:
		path.push_front(cursor)
		cursor = parents[cursor]
	return path


func _is_safe_move(candidate: Vector2i, grows: bool) -> bool:
	if not _inside_board(candidate) or body.is_empty():
		return false
	var tail := body[body.size() - 1]
	if body.has(candidate) and (candidate != tail or grows):
		return false
	var simulated: Array[Vector2i] = body.duplicate()
	simulated.push_front(candidate)
	if not grows:
		simulated.pop_back()
	if simulated.size() < 4:
		return true
	var simulated_tail := simulated[simulated.size() - 1]
	var blocked: Dictionary = {}
	for index in range(1, simulated.size() - 1):
		blocked[simulated[index]] = true
	var queue: Array[Vector2i] = [candidate]
	var visited: Dictionary = {candidate: true}
	while not queue.is_empty():
		var current: Vector2i = queue.pop_front()
		if current == simulated_tail:
			return true
		for neighbor in _board_neighbors(current):
			if not visited.has(neighbor) and not blocked.has(neighbor):
				visited[neighbor] = true
				queue.append(neighbor)
	return false


func _safest_available_neighbor() -> Vector2i:
	var best := INVALID_CELL
	var best_space := -1
	for neighbor in _board_neighbors(body[0]):
		if not _is_safe_move(neighbor, false):
			continue
		var open_space := _reachable_space(neighbor)
		if open_space > best_space:
			best_space = open_space
			best = neighbor
	return best


func _reachable_space(start: Vector2i) -> int:
	var blocked: Dictionary = {}
	for cell in body:
		blocked[cell] = true
	blocked.erase(start)
	var queue: Array[Vector2i] = [start]
	var visited: Dictionary = {start: true}
	while not queue.is_empty():
		var current: Vector2i = queue.pop_front()
		for neighbor in _board_neighbors(current):
			if not visited.has(neighbor) and not blocked.has(neighbor):
				visited[neighbor] = true
				queue.append(neighbor)
	return visited.size()


func _board_neighbors(cell: Vector2i) -> Array[Vector2i]:
	var neighbors: Array[Vector2i] = []
	for direction: Vector2i in [Vector2i.RIGHT, Vector2i.LEFT, Vector2i.DOWN, Vector2i.UP]:
		var candidate: Vector2i = cell + direction
		if _inside_board(candidate):
			neighbors.append(candidate)
	return neighbors


func _ordered_board_neighbors(cell: Vector2i, preferred_direction: Vector2i) -> Array[Vector2i]:
	var neighbors := _board_neighbors(cell)
	neighbors.sort_custom(func(first: Vector2i, second: Vector2i) -> bool:
		return _grid_dot(first - cell, preferred_direction) > _grid_dot(second - cell, preferred_direction)
	)
	return neighbors


func _grid_dot(first: Vector2i, second: Vector2i) -> int:
	return first.x * second.x + first.y * second.y


func _inside_board(cell: Vector2i) -> bool:
	return cell.x >= 0 and cell.x < BOARD_SIZE and cell.y >= 0 and cell.y < BOARD_SIZE


func _apple_growth_amount(kind: String) -> float:
	if kind == "initial":
		return 1.0
	var fill_ratio := float(body.size()) / float(BOARD_SIZE * BOARD_SIZE)
	if fill_ratio < 0.35:
		return 0.20
	if fill_ratio < 0.70:
		return 0.05
	return 0.04


func _build_world() -> void:
	var environment := WorldEnvironment.new()
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color("#061725")
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color("#7f9baa")
	env.ambient_light_energy = 0.23
	# Linear mapping keeps the stylized pink/green palette saturated instead of
	# shifting the shaded tube toward purple.
	env.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	env.fog_enabled = true
	env.fog_light_color = Color("#0c3045")
	env.fog_light_energy = 0.18
	env.fog_density = 0.0035
	environment.environment = env
	add_child(environment)

	var floor := MeshInstance3D.new()
	var floor_mesh := BoxMesh.new()
	# The grass now reaches the island edge. Rocks, not a gray frame, define the
	# playable boundary; only the dark soil thickness remains visible from side.
	floor_mesh.size = Vector3(BOARD_SIZE, 0.50, BOARD_SIZE)
	floor.mesh = floor_mesh
	floor.position = Vector3(0, -0.30, 0)
	floor.material_override = _material(FLOOR_COLOR, 0.0, 0.0)
	add_child(floor)

	_add_ocean()
	_build_board_tiles()

	_add_rock_ring()

	var key_light := DirectionalLight3D.new()
	key_light.rotation_degrees = Vector3(-54, -35, 0)
	key_light.light_color = Color("#ffffff")
	key_light.light_energy = 1.12
	key_light.shadow_enabled = true
	key_light.light_angular_distance = 1.35
	key_light.shadow_blur = 1.10
	key_light.shadow_bias = 0.012
	key_light.shadow_normal_bias = 0.16
	add_child(key_light)

	var rim := OmniLight3D.new()
	rim.position = Vector3(-4, 5, 4)
	# A cool, restrained fill keeps the grass green and the rocks neutral;
	# the snake's own material provides the magenta highlight.
	rim.light_color = Color("#9fb6c6")
	rim.light_energy = 0.72
	rim.omni_range = 20.0
	add_child(rim)

	camera = Camera3D.new()
	# Moderate isometric inclination: enough side view for tube volume without
	# becoming either a profile shot or a near top-down board view.
	camera.position = CAMERA_OFFSET
	camera.look_at_from_position(camera.position, Vector3(0, 0, 0), Vector3.UP)
	camera.fov = 50.0
	camera.current = true
	add_child(camera)


func _add_ocean() -> void:
	var ocean := MeshInstance3D.new()
	ocean.name = "AnimatedOcean"
	var ocean_mesh := PlaneMesh.new()
	ocean_mesh.size = Vector2(72.0, 72.0)
	ocean_mesh.subdivide_width = 128
	ocean_mesh.subdivide_depth = 128
	ocean.mesh = ocean_mesh
	ocean.position = Vector3(0, -1.02, 0)
	var water_material := ShaderMaterial.new()
	water_material.shader = WATER_SHADER
	ocean.material_override = water_material
	ocean.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(ocean)


func _update_camera(delta: float) -> void:
	if not camera or body.is_empty():
		return
	var head_position := _world_position(body[0])
	var desired_focus := Vector3(
		clampf(head_position.x * CAMERA_FOLLOW_STRENGTH, -2.7, 2.7),
		0.12,
		clampf(head_position.z * CAMERA_FOLLOW_STRENGTH, -2.7, 2.7)
	)
	var follow_weight := 1.0 - exp(-delta * 2.15)
	camera_focus = camera_focus.lerp(desired_focus, follow_weight)
	var floating_motion := Vector3(
		sin(camera_motion_time * 0.43) * 0.055,
		sin(camera_motion_time * 0.62) * 0.075,
		cos(camera_motion_time * 0.39) * 0.055
	)
	camera.position = camera_focus + CAMERA_OFFSET + floating_motion
	camera.look_at(camera_focus + Vector3(0, 0.18, 0), Vector3.UP)


func _build_board_tiles() -> void:
	var tile_colors := [TILE_A, TILE_B]
	for y in BOARD_SIZE:
		for x in BOARD_SIZE:
			var tile := MeshInstance3D.new()
			var tile_mesh := BoxMesh.new()
			tile_mesh.size = Vector3(1.005, 0.09, 1.005)
			tile.mesh = tile_mesh
			tile.position = _world_position(Vector2i(x, y)) + Vector3(0, 0.03, 0)
			tile.material_override = _material(tile_colors[(x + y) % 2], 0.03, 0.0)
			add_child(tile)


func _add_rock_ring() -> void:
	var rock_materials := [
		_material(Color("#4b5358"), 0.01, 0.0),
		_material(Color("#60676a"), 0.01, 0.0),
		_material(Color("#39434a"), 0.01, 0.0),
	]
	rock_materials[0].roughness = 0.88
	rock_materials[1].roughness = 0.84
	rock_materials[2].roughness = 0.91
	var positions: Array[Vector3] = []
	# Two staggered rows of large boulders create a thick natural coastline and
	# fully replace the former gray platform frame.
	for lane in range(2):
		var edge_distance := 8.30 + float(lane) * 0.56
		for step in range(25):
			var coordinate := -8.40 + float(step) * 0.70 + (0.35 if lane == 1 else 0.0)
			positions.append(Vector3(coordinate + rng.randf_range(-0.12, 0.12), -0.12, -edge_distance + rng.randf_range(-0.10, 0.10)))
			positions.append(Vector3(coordinate + rng.randf_range(-0.12, 0.12), -0.12, edge_distance + rng.randf_range(-0.10, 0.10)))
			positions.append(Vector3(-edge_distance + rng.randf_range(-0.10, 0.10), -0.12, coordinate + rng.randf_range(-0.12, 0.12)))
			positions.append(Vector3(edge_distance + rng.randf_range(-0.10, 0.10), -0.12, coordinate + rng.randf_range(-0.12, 0.12)))
	for index in positions.size():
		var rock := ROCK_SCENES[index % ROCK_SCENES.size()].instantiate() as Node3D
		var size_factor := rng.randf_range(0.72, 1.12)
		rock.scale = Vector3(size_factor * rng.randf_range(0.88, 1.15), size_factor * rng.randf_range(0.88, 1.18), size_factor * rng.randf_range(0.88, 1.15))
		rock.position = positions[index]
		rock.rotation_degrees = Vector3(rng.randf_range(-7, 7), rng.randf_range(0, 360), rng.randf_range(-7, 7))
		_apply_material_to_model(rock, rock_materials[index % rock_materials.size()])
		add_child(rock)


func _apply_material_to_model(node: Node, material: Material) -> void:
	if node is MeshInstance3D:
		(node as MeshInstance3D).material_override = material
		(node as MeshInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	for child in node.get_children():
		_apply_material_to_model(child, material)


func _build_hud() -> void:
	var layer := CanvasLayer.new()
	layer.layer = 10
	add_child(layer)
	var score_panel := Panel.new()
	score_panel.position = Vector2(24, 24)
	score_panel.size = Vector2(138, 52)
	score_panel.add_theme_stylebox_override("panel", _rounded_panel(Color(0.02, 0.035, 0.055, 0.92), 24, Color(1, 1, 1, 0.08)))
	score_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(score_panel)
	var score_icon := Panel.new()
	score_icon.position = Vector2(8, 8)
	score_icon.size = Vector2(36, 36)
	score_icon.add_theme_stylebox_override("panel", _rounded_panel(Color("#f5b941"), 18, Color("#fff3b0")))
	score_icon.mouse_filter = Control.MOUSE_FILTER_IGNORE
	score_panel.add_child(score_icon)
	var score_icon_text := Label.new()
	score_icon_text.text = "P"
	score_icon_text.position = Vector2(11, 4)
	score_icon_text.add_theme_font_size_override("font_size", 22)
	score_icon_text.add_theme_color_override("font_color", Color("#4b2c08"))
	score_icon_text.mouse_filter = Control.MOUSE_FILTER_IGNORE
	score_icon.add_child(score_icon_text)
	score_label = Label.new()
	score_label.position = Vector2(57, 10)
	score_label.add_theme_font_size_override("font_size", 25)
	score_label.add_theme_color_override("font_color", Color("#f8fafc"))
	score_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	score_panel.add_child(score_label)
	_update_hud()


func _update_hud() -> void:
	if not score_label:
		return
	score_label.text = "%03d" % score


func _rounded_panel(color: Color, radius: int, border_color: Color) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = color
	style.border_color = border_color
	style.border_width_left = 1
	style.border_width_top = 1
	style.border_width_right = 1
	style.border_width_bottom = 1
	style.corner_radius_top_left = radius
	style.corner_radius_top_right = radius
	style.corner_radius_bottom_left = radius
	style.corner_radius_bottom_right = radius
	return style


func _render_snake() -> void:
	for node in body_nodes:
		node.queue_free()
	body_nodes.clear()
	var points: Array[Vector3] = []
	for index in range(body.size() - 1, -1, -1):
		points.append(_world_position(body[index]) + Vector3(0, 0.52, 0))
	points = _round_tube_path(points)
	if points.size() > 1:
		# A soft projected ribbon guarantees a readable contact shadow even on the
		# compatibility renderer, while the directional light supplies volume.
		snake_shadow_node = MeshInstance3D.new()
		snake_shadow_node.mesh = _shadow_ribbon_mesh(points, 0.58)
		snake_shadow_node.material_override = _contact_shadow_material()
		snake_shadow_node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(snake_shadow_node)
		body_nodes.append(snake_shadow_node)
		snake_inner_node = MeshInstance3D.new()
		snake_inner_node.mesh = _tube_mesh(points, 0.56, 24)
		snake_inner_node.material_override = _snake_material(SNAKE_COLOR, 0.088)
		add_child(snake_inner_node)
		body_nodes.append(snake_inner_node)
		var tail_cap := MeshInstance3D.new()
		var tail_mesh := SphereMesh.new()
		tail_mesh.radius = 0.56
		tail_mesh.height = 1.12
		tail_cap.mesh = tail_mesh
		tail_cap.position = points[0]
		tail_cap.material_override = _snake_material(SNAKE_COLOR, 0.088)
		add_child(tail_cap)
		body_nodes.append(tail_cap)
	if body.size() > 1:
		var direction := body[0] - body[1]
		var forward := Vector3(direction.x, 0, direction.y).normalized()
		var side := Vector3(-forward.z, 0, forward.x)
		var yaw := atan2(forward.x, forward.z)
		var head_position := _world_position(body[0]) + Vector3(0, 0.58, 0)
		var head := MeshInstance3D.new()
		var head_mesh := SphereMesh.new()
		head_mesh.radius = 0.58
		head_mesh.height = 1.16
		head.mesh = head_mesh
		head.scale = Vector3(0.88, 0.78, 1.22)
		head.position = head_position
		head.rotation.y = yaw
		head.material_override = _snake_material(SNAKE_HEAD_COLOR, 0.045)
		add_child(head)
		body_nodes.append(head)

		# Elongated snout makes the silhouette read as a snake, while the glass
		# dome, collar and antenna turn it into LiveLoop's astronaut character.
		var snout := MeshInstance3D.new()
		var snout_mesh := SphereMesh.new()
		snout_mesh.radius = 0.43
		snout_mesh.height = 0.86
		snout.mesh = snout_mesh
		snout.scale = Vector3(0.92, 0.55, 0.72)
		snout.position = head_position + forward * 0.50 + Vector3(0, -0.08, 0)
		snout.rotation.y = yaw
		snout.material_override = _snake_material(SNAKE_HEAD_COLOR, 0.040)
		add_child(snout)
		body_nodes.append(snout)

		for eye_side in [-1.0, 1.0]:
			var eye := MeshInstance3D.new()
			var eye_mesh := SphereMesh.new()
			var eye_radius := 0.215 if eye_side < 0.0 else 0.190
			eye_mesh.radius = eye_radius
			eye_mesh.height = eye_radius * 2.0
			eye.mesh = eye_mesh
			var uneven_height := 0.37 if eye_side < 0.0 else 0.30
			eye.position = head_position + forward * 0.49 + side * eye_side * 0.30 + Vector3(0, uneven_height, 0)
			eye.material_override = _material(Color("#fffdf2"), 0.0, 0.09)
			add_child(eye)
			body_nodes.append(eye)
			var pupil := MeshInstance3D.new()
			var pupil_mesh := SphereMesh.new()
			pupil_mesh.radius = 0.074
			pupil_mesh.height = 0.18
			pupil.mesh = pupil_mesh
			pupil.scale = Vector3(0.62, 1.25, 0.62)
			# Crossed, vertically uneven pupils create the intentionally goofy,
			# slightly tipsy expression requested for the character.
			var pupil_height := 0.045 if eye_side < 0.0 else -0.018
			pupil.position = eye.position + forward * 0.175 - side * eye_side * 0.038 + Vector3(0, pupil_height, 0)
			pupil.material_override = _material(Color("#0a1320"), 0.0, 0.0)
			add_child(pupil)
			body_nodes.append(pupil)

		for nostril_side in [-1.0, 1.0]:
			var nostril := MeshInstance3D.new()
			var nostril_mesh := SphereMesh.new()
			nostril_mesh.radius = 0.035
			nostril_mesh.height = 0.07
			nostril.mesh = nostril_mesh
			nostril.position = head_position + forward * 0.80 + side * nostril_side * 0.13 + Vector3(0, -0.02, 0)
			nostril.material_override = _material(Color("#51103e"), 0.0, 0.0)
			add_child(nostril)
			body_nodes.append(nostril)

		var helmet_glass := MeshInstance3D.new()
		var glass_mesh := SphereMesh.new()
		glass_mesh.radius = 0.70
		glass_mesh.height = 1.40
		helmet_glass.mesh = glass_mesh
		helmet_glass.scale = Vector3(1.00, 0.92, 1.13)
		helmet_glass.position = head_position + Vector3(0, 0.08, 0)
		helmet_glass.rotation.y = yaw
		helmet_glass.material_override = _helmet_glass_material()
		helmet_glass.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(helmet_glass)
		body_nodes.append(helmet_glass)

		var collar := MeshInstance3D.new()
		var collar_mesh := TorusMesh.new()
		collar_mesh.inner_radius = 0.53
		collar_mesh.outer_radius = 0.72
		collar_mesh.rings = 16
		collar_mesh.ring_segments = 32
		collar.mesh = collar_mesh
		collar.position = head_position + Vector3(0, -0.37, 0)
		collar.material_override = _material(Color("#dce8ee"), 0.58, 0.04)
		add_child(collar)
		body_nodes.append(collar)

		var antenna := MeshInstance3D.new()
		var antenna_mesh := CylinderMesh.new()
		antenna_mesh.top_radius = 0.025
		antenna_mesh.bottom_radius = 0.04
		antenna_mesh.height = 0.46
		antenna.mesh = antenna_mesh
		antenna.position = head_position - side * 0.48 + Vector3(0, 0.62, 0)
		antenna.rotation_degrees.z = -12.0
		antenna.material_override = _material(Color("#b8c7d0"), 0.50, 0.02)
		add_child(antenna)
		body_nodes.append(antenna)
		var antenna_light := MeshInstance3D.new()
		var antenna_light_mesh := SphereMesh.new()
		antenna_light_mesh.radius = 0.10
		antenna_light_mesh.height = 0.20
		antenna_light.mesh = antenna_light_mesh
		antenna_light.position = antenna.position + Vector3(0, 0.25, 0)
		antenna_light.material_override = _material(Color("#74ecff"), 0.10, 1.25)
		add_child(antenna_light)
		body_nodes.append(antenna_light)

	for node in collectible_nodes:
		node.queue_free()
	collectible_nodes.clear()
	for index in apples.size():
		_create_apple_visual(apples[index], index)


func _create_apple_visual(cell: Vector2i, index: int) -> void:
	var apple_anchor := Node3D.new()
	apple_anchor.name = "FloatingApple_%02d" % index
	var base_position := _world_position(cell) + Vector3(0, 0.66, 0)
	apple_anchor.position = base_position
	apple_anchor.set_meta("base_position", base_position)
	apple_anchor.set_meta("phase", float(index) * 0.73)
	add_child(apple_anchor)
	collectible_nodes.append(apple_anchor)
	var apple := MeshInstance3D.new()
	var apple_mesh := SphereMesh.new()
	apple_mesh.radius = 0.33
	apple_mesh.height = 0.66
	apple.mesh = apple_mesh
	apple.scale = Vector3(1.0, 0.92, 1.0)
	apple.material_override = _apple_material()
	apple_anchor.add_child(apple)
	for lobe_side in [-1.0, 1.0]:
		var lobe := MeshInstance3D.new()
		var lobe_mesh := SphereMesh.new()
		lobe_mesh.radius = 0.21
		lobe_mesh.height = 0.42
		lobe.mesh = lobe_mesh
		lobe.position = Vector3(0.13 * lobe_side, 0.15, 0)
		lobe.material_override = _apple_material()
		apple_anchor.add_child(lobe)
	var stem := MeshInstance3D.new()
	var stem_mesh := CylinderMesh.new()
	stem_mesh.top_radius = 0.035
	stem_mesh.bottom_radius = 0.045
	stem_mesh.height = 0.22
	stem.mesh = stem_mesh
	stem.position = Vector3(0, 0.38, 0)
	stem.material_override = _material(Color("#5b371e"), 0.0, 0.0)
	apple_anchor.add_child(stem)
	var leaf := MeshInstance3D.new()
	var leaf_mesh := SphereMesh.new()
	leaf_mesh.radius = 0.12
	leaf_mesh.height = 0.09
	leaf.mesh = leaf_mesh
	leaf.scale = Vector3(1.45, 0.45, 0.75)
	leaf.position = Vector3(0.13, 0.48, 0)
	leaf.rotation_degrees = Vector3(0, 20, -22)
	leaf.material_override = _material(Color("#8cff9b"), 0.0, 0.35)
	apple_anchor.add_child(leaf)
	var apple_light := OmniLight3D.new()
	apple_light.light_color = Color("#ff3158")
	apple_light.light_energy = 0.82
	apple_light.omni_range = 2.35
	apple_light.shadow_enabled = false
	apple_anchor.add_child(apple_light)


func _update_apple_animation() -> void:
	for node in collectible_nodes:
		if not is_instance_valid(node):
			continue
		var phase := float(node.get_meta("phase", 0.0))
		var base_position: Vector3 = node.get_meta("base_position", node.position)
		node.position = base_position + Vector3(0, sin(camera_motion_time * 2.35 + phase) * 0.13, 0)
		node.rotation.y = camera_motion_time * 0.82 + phase
		var pulse := 1.0 + sin(camera_motion_time * 3.1 + phase) * 0.035
		node.scale = Vector3.ONE * pulse


func _apple_material() -> StandardMaterial3D:
	var material := _material(APPLE_COLOR, 0.10, 1.15)
	material.roughness = 0.16
	return material


func _helmet_glass_material() -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.albedo_color = Color(0.46, 0.88, 1.0, 0.20)
	material.metallic = 0.18
	material.roughness = 0.08
	material.emission_enabled = true
	material.emission = Color("#7de9ff")
	material.emission_energy_multiplier = 0.09
	return material


func _round_tube_path(points: Array[Vector3]) -> Array[Vector3]:
	# Insert short diagonal samples at each 90-degree turn.  The tube mesh then
	# bends like a continuous rounded pipe instead of making square elbows.
	var rounded: Array[Vector3] = []
	if points.size() < 3:
		return points
	for index in points.size():
		if index == 0 or index == points.size() - 1:
			rounded.append(points[index])
			continue
		var previous: Vector3 = points[index - 1]
		var current: Vector3 = points[index]
		var following: Vector3 = points[index + 1]
		var incoming := (current - previous).normalized()
		var outgoing := (following - current).normalized()
		if abs(incoming.dot(outgoing)) > 0.98:
			rounded.append(current)
			continue
		rounded.append(current - incoming * 0.30)
		rounded.append(current - incoming * 0.13 + outgoing * 0.13)
		rounded.append(current + outgoing * 0.30)
	return rounded


func _tube_mesh(points: Array[Vector3], radius: float, sides: int) -> ArrayMesh:
	var vertices := PackedVector3Array()
	var normals := PackedVector3Array()
	var indices := PackedInt32Array()
	for index in points.size():
		var previous: Vector3 = points[maxi(0, index - 1)]
		var following: Vector3 = points[mini(points.size() - 1, index + 1)]
		var tangent := (following - previous).normalized()
		var side := tangent.cross(Vector3.UP)
		if side.length() < 0.01:
			side = tangent.cross(Vector3.RIGHT)
		side = side.normalized()
		var up := side.cross(tangent).normalized()
		for ring in sides:
			var angle := TAU * float(ring) / float(sides)
			var normal := (side * cos(angle) + up * sin(angle)).normalized()
			vertices.append(points[index] + normal * radius)
			normals.append(normal)
	for index in range(points.size() - 1):
		for ring in sides:
			var next_ring := (ring + 1) % sides
			var a := index * sides + ring
			var b := index * sides + next_ring
			var c := (index + 1) * sides + next_ring
			var d := (index + 1) * sides + ring
			indices.append_array([a, b, c, a, c, d])
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_INDEX] = indices
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh


func _shadow_ribbon_mesh(points: Array[Vector3], half_width: float) -> ArrayMesh:
	var vertices := PackedVector3Array()
	var normals := PackedVector3Array()
	var indices := PackedInt32Array()
	for index in points.size():
		var previous: Vector3 = points[maxi(0, index - 1)]
		var following: Vector3 = points[mini(points.size() - 1, index + 1)]
		var tangent := following - previous
		tangent.y = 0.0
		if tangent.length() < 0.01:
			tangent = Vector3.FORWARD
		var side := Vector3(-tangent.z, 0, tangent.x).normalized()
		var center := Vector3(points[index].x + 0.12, 0.105, points[index].z + 0.15)
		vertices.append(center - side * half_width)
		vertices.append(center + side * half_width)
		normals.append(Vector3.UP)
		normals.append(Vector3.UP)
	for index in range(points.size() - 1):
		var a := index * 2
		var b := a + 1
		var c := a + 3
		var d := a + 2
		indices.append_array([a, b, c, a, c, d])
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_INDEX] = indices
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh


func _contact_shadow_material() -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.albedo_color = Color(0.025, 0.012, 0.028, 0.34)
	material.roughness = 1.0
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	return material


func _seed_collectibles() -> void:
	apples.clear()
	apple_kinds.clear()
	for cell in INITIAL_APPLE_CELLS:
		if cell not in body:
			apples.append(cell)
			apple_kinds[cell] = "initial"
	while apples.size() < INITIAL_APPLE_COUNT:
		_spawn_apple("initial")


func _ensure_apples() -> void:
	if not apples.is_empty():
		return
	_spawn_apple("gift" if gifted_apple_budget > 0 else "idle")


func _spawn_apple(kind: String) -> void:
	var free_cells: Array[Vector2i] = []
	for cell in route:
		if cell not in body and cell not in apples:
			free_cells.append(cell)
	free_cells.shuffle()
	if not free_cells.is_empty():
		var cell: Vector2i = free_cells.pop_back()
		if kind != "initial" and body.size() > 1 and body.size() < int(BOARD_SIZE * BOARD_SIZE * 0.42):
			var head := body[0]
			var forward := body[0] - body[1]
			var preferred: Array[Vector2i] = []
			var interior: Array[Vector2i] = []
			for candidate in free_cells:
				var delta := candidate - head
				var head_distance: int = abs(delta.x) + abs(delta.y)
				if _grid_dot(delta, forward) >= 0 and head_distance >= 4 and head_distance <= 10 and _distance_from_body(candidate) >= 2:
					preferred.append(candidate)
					if candidate.x >= 2 and candidate.x <= BOARD_SIZE - 3 and candidate.y >= 2 and candidate.y <= BOARD_SIZE - 3:
						interior.append(candidate)
			if not preferred.is_empty():
				# Most spawns use the playable interior; a smaller share still uses the
				# outer lanes so the full arena remains active and visually varied.
				if not interior.is_empty() and rng.randf() < 0.80:
					cell = interior[rng.randi_range(0, interior.size() - 1)]
				else:
					cell = preferred[rng.randi_range(0, preferred.size() - 1)]
		apples.append(cell)
		apple_kinds[cell] = kind


func _distance_from_body(cell: Vector2i) -> int:
	var distance := BOARD_SIZE * 2
	for segment in body:
		distance = mini(distance, abs(cell.x - segment.x) + abs(cell.y - segment.y))
	return distance


func _reset_small_body() -> void:
	body.clear()
	var head_x := BOARD_SIZE - 3
	var row := BOARD_SIZE / 2
	for offset in INITIAL_LENGTH:
		body.append(Vector2i(head_x - offset, row))


func _world_position(cell: Vector2i) -> Vector3:
	var half := float(BOARD_SIZE - 1) / 2.0
	return Vector3((float(cell.x) - half) * CELL_SIZE, 0, (float(cell.y) - half) * CELL_SIZE)


func _material(color: Color, metallic: float, emission_strength: float) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.metallic = metallic
	material.roughness = 0.34
	if emission_strength > 0.0:
		material.emission_enabled = true
		material.emission = color
		material.emission_energy_multiplier = emission_strength
	return material


func _snake_material(color: Color, wave_amount: float) -> ShaderMaterial:
	var material := ShaderMaterial.new()
	material.shader = SNAKE_SHADER
	material.set_shader_parameter("base_color", color)
	material.set_shader_parameter("secondary_color", SNAKE_SECONDARY_COLOR)
	material.set_shader_parameter("accent_color", SNAKE_ACCENT_COLOR)
	material.set_shader_parameter("wave_amount", wave_amount)
	material.set_shader_parameter("wave_speed", 1.72)
	material.set_shader_parameter("roughness_value", 0.90)
	return material


func set_external_paused(value: bool) -> void:
	external_paused = value
	last_external_action = "pause" if value else "resume"


func set_external_running(value: bool) -> void:
	simulation_running = value
	external_paused = false
	last_external_action = "run" if value else "stop"


func apply_liveloop_action(action: String, intensity: int = 1, _source_event_id: String = "") -> bool:
	last_external_action = action
	var amount := maxi(1, intensity)
	match action:
		"run", "left", "right", "rest", "collect":
			simulation_running = true
			return true
		"gift_apple", "boost":
			gifted_apple_budget += amount
			_ensure_apples()
			return true
		"gift_apples_10", "jump":
			gifted_apple_budget += 10 * amount
			_ensure_apples()
			return true
		"gift_apples_30", "shield":
			gifted_apple_budget += 30 * amount
			_ensure_apples()
			return true
		"restart":
			restart_arena()
			return true
		"capture":
			_save_preview_capture()
			return true
		"kill":
			external_paused = true
			return true
	return false


func restart_arena() -> void:
	graph.clear()
	route.clear()
	route_indexes.clear()
	apples.clear()
	apple_kinds.clear()
	gifted_apple_budget = 0
	growth_progress = 0.0
	completion_restart_timer = -1.0
	total_ticks = 0
	apples_eaten = 0
	score = 0
	strategy_index = 0
	strategy_ticks = 0
	route = _build_organic_route()
	for index in route.size():
		route_indexes[route[index]] = index
	_reset_small_body()
	simulation_running = true
	external_paused = false
	_seed_collectibles()
	_render_snake()
	_update_hud()


func snapshot_for_bridge() -> Dictionary:
	var head := body[0] if not body.is_empty() else Vector2i.ZERO
	return {
		"connected": true,
		"alive": not external_paused,
		"completed": body.size() >= route.size() or completion_restart_timer >= 0.0,
		"score": score,
		"energy": 100,
		"length": body.size(),
		"apples_eaten": apples_eaten,
		"apples_on_board": apples.size(),
		"apple_cells": _apple_cells_snapshot(),
		"growth_progress": growth_progress,
		"gifted_apple_budget": gifted_apple_budget,
		"paused": external_paused,
		"running": simulation_running,
		"last_action": last_external_action,
		"head": {"x": head.x, "y": head.y}
	}


func _apple_cells_snapshot() -> Array[Dictionary]:
	var result: Array[Dictionary] = []
	for cell in apples:
		result.append({"x": cell.x, "y": cell.y, "kind": str(apple_kinds.get(cell, "idle"))})
	return result


func _build_organic_route() -> Array[Vector2i]:
	var block_width := BOARD_SIZE / 2
	var block_height := BOARD_SIZE / 2
	for y in BOARD_SIZE:
		for x in BOARD_SIZE:
			graph[Vector2i(x, y)] = []
	for block_y in block_height:
		for block_x in block_width:
			var left := block_x * 2
			var top := block_y * 2
			_connect_cell(Vector2i(left, top), Vector2i(left + 1, top))
			_connect_cell(Vector2i(left + 1, top), Vector2i(left + 1, top + 1))
			_connect_cell(Vector2i(left + 1, top + 1), Vector2i(left, top + 1))
			_connect_cell(Vector2i(left, top + 1), Vector2i(left, top))
	var visited := {Vector2i(0, 0): true}
	var frontier: Array[Dictionary] = []
	for edge in [Vector2i(1, 0), Vector2i(0, 1)]:
		frontier.append({"a": Vector2i(0, 0), "b": edge})
	while not frontier.is_empty():
		var edge: Dictionary = frontier.pop_at(rng.randi_range(0, frontier.size() - 1))
		var next_block: Vector2i = edge["b"]
		if visited.has(next_block):
			continue
		visited[next_block] = true
		var block_x: int = next_block.x
		var block_y: int = next_block.y
		for direction in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
			var neighbor: Vector2i = next_block + direction
			if neighbor.x >= 0 and neighbor.x < block_width and neighbor.y >= 0 and neighbor.y < block_height and not visited.has(neighbor):
				frontier.append({"a": next_block, "b": neighbor})
		_join_block_edge(edge["a"], edge["b"])
	var result: Array[Vector2i] = []
	var current := Vector2i(0, 0)
	var previous := Vector2i(-99, -99)
	while result.size() < BOARD_SIZE * BOARD_SIZE:
		result.append(current)
		var choices: Array[Vector2i] = []
		for candidate in graph[current]:
			if candidate != previous:
				choices.append(candidate)
		choices.sort_custom(func(first: Vector2i, second: Vector2i) -> bool:
			return first.y < second.y or (first.y == second.y and first.x < second.x)
		)
		var following: Vector2i = choices[0]
		if following == result[0]:
			break
		previous = current
		current = following
	return result


func _connect_cell(first: Vector2i, second: Vector2i) -> void:
	if not graph[first].has(second):
		graph[first].append(second)
	if not graph[second].has(first):
		graph[second].append(first)


func _disconnect_cell(first: Vector2i, second: Vector2i) -> void:
	graph[first].erase(second)
	graph[second].erase(first)


func _join_block_edge(first_block: Vector2i, second_block: Vector2i) -> void:
	if first_block.y == second_block.y:
		var left_x := mini(first_block.x, second_block.x)
		var top := first_block.y * 2
		var left_top := Vector2i(left_x * 2 + 1, top)
		var left_bottom := Vector2i(left_x * 2 + 1, top + 1)
		var right_top := Vector2i((left_x + 1) * 2, top)
		var right_bottom := Vector2i((left_x + 1) * 2, top + 1)
		_disconnect_cell(left_top, left_bottom)
		_disconnect_cell(right_top, right_bottom)
		_connect_cell(left_top, right_top)
		_connect_cell(left_bottom, right_bottom)
	else:
		var top_y := mini(first_block.y, second_block.y)
		var left := first_block.x * 2
		var top_left := Vector2i(left, top_y * 2 + 1)
		var top_right := Vector2i(left + 1, top_y * 2 + 1)
		var bottom_left := Vector2i(left, (top_y + 1) * 2)
		var bottom_right := Vector2i(left + 1, (top_y + 1) * 2)
		_disconnect_cell(top_left, top_right)
		_disconnect_cell(bottom_left, bottom_right)
		_connect_cell(top_left, bottom_left)
		_connect_cell(top_right, bottom_right)
