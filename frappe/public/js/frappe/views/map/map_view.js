/**
 * frappe.views.MapView
 */
frappe.provide("frappe.utils");
frappe.provide("frappe.views");

frappe.views.MapView = class MapView extends frappe.views.ListView {
	get view_name() {
		// __("Map")
		return "Map";
	}

	setup_defaults() {
		this.hide_sort_selector = true;
		super.setup_defaults();
		this.page_title = __("{0} Map", [this.page_title]);
	}

	setup_view() {
		this.map_id = frappe.dom.get_unique_id();
		this.$result.html(`<div id="${this.map_id}" class="map-view-container"></div>`);

		L.Icon.Default.imagePath = frappe.utils.map_defaults.image_path;
		this.map = L.map(this.map_id).setView(
			frappe.utils.map_defaults.center,
			frappe.utils.map_defaults.zoom
		);

		L.tileLayer("http://{s}.tile.osm.org/{z}/{x}/{y}.png", {
			attribution:
				'&copy; <a href="http://osm.org/copyright">OpenStreetMap</a> contributors',
		}).addTo(this.map);
	}

		this.bind_leaflet_locate_control();
		L.control.scale().addTo(this.map);
	}

	render() {
		this.get_coords().then(() => {
			this.render_map_data();
		});
		this.$paging_area.find(".level-left").append("<div></div>");
	}

	render_map_data() {
		// Clear existing markers
		if (this.markerLayer) {
			this.map.removeLayer(this.markerLayer);
		}

		if (this.coords.features && this.coords.features.length) {
			this.markerLayer = L.featureGroup();

			this.coords.features.forEach((coords) => {
				const marker = L.geoJSON(coords).bindPopup(
					frappe.utils.get_form_link(this.doctype, coords.properties.name, true)
				);
				this.markerLayer.addLayer(marker);
			});

			this.markerLayer.addTo(this.map);

			// Fit bounds to show all markers
			this.map.fitBounds(this.markerLayer.getBounds());
		}
	}

	render_map() {
		const me = this;
		me.editableLayers = new L.FeatureGroup();
		me.data.forEach((value) => {
			me.gelocation_fields.forEach((field) => {
				const geometry_value = value[field];
				const data_layers = new L.LayerGroup().addLayer(
					L.geoJson(JSON.parse(geometry_value), {
						pointToLayer: function (geoJsonPoint, latlng) {
							if (geoJsonPoint.properties.point_type == "circle") {
								return L.circle(latlng, { radius: geoJsonPoint.properties.radius })
									.bindPopup(me.get_popup(value, latlng))
									.bindTooltip(me.get_tooltip(value));
							} else if (geoJsonPoint.properties.point_type == "circlemarker") {
								return L.circleMarker(latlng, {
									radius: geoJsonPoint.properties.radius,
								})
									.bindPopup(me.get_popup(value, latlng))
									.bindTooltip(me.get_tooltip(value));
							} else {
								return L.marker(latlng)
									.bindPopup(me.get_popup(value, latlng))
									.bindTooltip(me.get_tooltip(value));
							}
						},
					})
				);
				me.add_non_group_layers(data_layers, me.editableLayers);
			});
		});
		try {
			me.map.flyToBounds(me.editableLayers.getBounds(), {
				animate: false,
				padding: [50, 50],
			});
		} catch (err) {
			// suppress error if layer has a point.
		}
		me.editableLayers.addTo(me.map);

		me.map._onResize();
	}

	add_non_group_layers(source_layer, target_group) {
		// https://gis.stackexchange.com/a/203773
		// Would benefit from https://github.com/Leaflet/Leaflet/issues/4461
		if (source_layer instanceof L.LayerGroup) {
			source_layer.eachLayer((layer) => {
				this.add_non_group_layers(layer, target_group);
			});
		} else {
			target_group.addLayer(source_layer);
		}
	}

	get_popup(value, latlng) {
		let text = Object.keys(this.list_fields).reduce((prev, f) => {
			return `${prev}<p><b>${__(this.list_fields[f])}</b>: ${__(value[f] || "")}</p>`;
		}, `<div class="text-center"><strong>${frappe.utils.get_form_link(this.doctype, value.name, true)}</strong></div>`);

		if (latlng?.lat && latlng?.lng) {
			let href = "";
			let label = "";
			if (frappe.boot.is_google_maps_enabled) {
				href = `https://www.google.com/maps/search/?api=1&query=${latlng.lat},${latlng.lng}`;
				label = __("Open in Google Maps");
			} else {
				href = `https://www.openstreetmap.org/directions?from=&to=${latlng.lat}%2C${latlng.lng}#map=13/${latlng.lat}/${latlng.lng}`;
				label = __("Open in OpenStreetMap");
			}
			if (href && label) {
				text += `<div class="text-center">
					<a class="mr-4 green" href="${href}" target="_blank">
						${frappe.utils.icon("map", "sm")} ${label}
					</a>
				</div>`;
			}
		}

		return text;
	}

	get_tooltip(value) {
		return `<b>${value.name}</b>`;
	}

	bind_leaflet_locate_control() {
		// To request location update and set location, sets current geolocation on load
		this.locate_control = L.control.locate({ position: "topright" });
		this.locate_control.addTo(this.map);
	}
};
