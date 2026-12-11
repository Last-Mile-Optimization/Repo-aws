function parseCsv(text) {
    const rows = [];
    let row = [], value = "", quoted = false;
    for (let i = 0; i < text.length; i += 1) {
        const char = text[i];
        if (char === '"' && text[i + 1] === '"') { value += char; i += 1; }
        else if (char === '"') quoted = !quoted;
        else if (char === ',' && !quoted) { row.push(value.trim()); value = ""; }
        else if ((char === '\n' || char === '\r') && !quoted) {
            if (char === '\r' && text[i + 1] === '\n') i += 1;
            row.push(value.trim());
            if (row.some(cell => cell)) rows.push(row);
            row = []; value = "";
        } else value += char;
    }
    row.push(value.trim());
    if (row.some(cell => cell)) rows.push(row);
    return rows;
}

function inspectBatchCsv(text) {
    const [headers, ...rows] = parseCsv(text);
    const required = [
        "purchase_date", "purchase_time", "carrier_datetime", "estimated_delivery_datetime",
        "price", "freight_value", "product_weight_g", "height_cm", "width_cm", "length_cm",
        "distance_km", "same_city", "customer_city", "seller_city", "category_name"
    ];
    const table = headers?.includes('order_purchase_timestamp');
    let fields = table ? [
        'order_purchase_timestamp','order_delivered_carrier_date','order_estimated_delivery_date',
        'carrier_month','purchase_hour','purchase_day_of_week','price','freight_value','product_weight_g',
        'volume_cm3','distance_km','same_city','customer_city','seller_city','category_name',
        'holiday_at_carrier','days_since_last_holiday','days_until_next_holiday',
        'ecommerce_event_at_carrier','days_since_last_ecommerce_event','days_until_next_ecommerce_event',
        'is_ecommerce_event_in_7_days','is_ecommerce_event_in_14_days','had_ecommerce_event_7_days_ago','had_ecommerce_event_14_days_ago',
        'carrier_available_days','delivery_time_per_km','freight_per_kg','product_density'
    ] : required;
    if(!table && headers?.includes('volume_cm3') && !['height_cm','width_cm','length_cm'].some(c=>headers.includes(c)))
        fields=fields.filter(c=>!['height_cm','width_cm','length_cm'].includes(c)).concat('volume_cm3');
    const missing = fields.filter(header => !headers?.includes(header));
    if(missing.length && headers?.includes('customer_city_encoded') && !headers.includes('purchase_date'))
        throw new Error('Este CSV contém variáveis já padronizadas. Envie dados brutos ou a tabela preparada em unidades originais.');
    if(missing.length)throw new Error(`O CSV não possui as colunas: ${missing.join(', ')}.`);
    if (!rows.length) throw new Error("O CSV não possui pedidos para analisar.");

    return {order_count: rows.length, format: table ? "prepared_table" : "raw_orders"};
}
