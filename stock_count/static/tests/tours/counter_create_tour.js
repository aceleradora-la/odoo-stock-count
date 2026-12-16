/** @odoo-module **/

import { registry } from "@web/core/registry";

// Un contador sin permisos de Inventario crea, confirma e inicia un recuento desde la app.

registry.category("web_tour.tours").add("stock_count_counter_creates", {
    steps: () => [
        {
            content: "App Recuentos: abrir la lista de recuentos",
            trigger: "[data-menu-xmlid='stock_count.menu_stock_count_app_counts']",
            run: "click",
        },
        {
            content: "Nuevo recuento",
            trigger: ".o_list_button_add",
            run: "click",
        },
        {
            content: "El supervisor viene propuesto",
            trigger: ".o_field_widget[name=user_id] input:value(Ana Torres)",
        },
        {
            content: "Elegir la ubicación",
            trigger: ".o_field_widget[name=location_ids] input",
            run: "edit Pasillo A",
        },
        {
            content: "Tomar la ubicación de la lista",
            trigger: ".o-autocomplete--dropdown-item:contains(Pasillo A)",
            run: "click",
        },
        {
            content: "La ubicación quedó elegida",
            trigger: ".o_field_widget[name=location_ids]:contains(Pasillo A)",
        },
        {
            content: "Confirmar",
            trigger: ".o_statusbar_buttons button[name=action_confirm]",
            run: "click",
        },
        {
            content: "Iniciar el conteo",
            trigger: ".o_statusbar_buttons button[name=action_start]",
            run: "click",
        },
        {
            content: "El recuento quedó en conteo y sin botones de supervisor",
            trigger:
                ".o_form_view:not(:has(button[name=action_start])):not(:has(button[name=action_to_review])) .o_field_widget[name=line_ids] .o_data_row",
        },
    ],
});
