/**
 * AWS Cost Analysis Dashboard
 * Frontend JavaScript for interacting with the cost analysis API
 */

const API_BASE = '';

// DOM Elements
const elements = {
    blendedRate: document.getElementById('blended-rate'),
    totalUndiscounted: document.getElementById('total-undiscounted'),
    totalDiscounted: document.getElementById('total-discounted'),
    totalSavings: document.getElementById('total-savings'),
    serviceSelect: document.getElementById('service-select'),
    serviceUndiscounted: document.getElementById('service-undiscounted'),
    serviceDiscounted: document.getElementById('service-discounted'),
    serviceDiscountRate: document.getElementById('service-discount-rate'),
    discountsBody: document.getElementById('discounts-body'),
    ratesBody: document.getElementById('rates-body'),
    // Modals
    discountModal: document.getElementById('discount-modal'),
    rateModal: document.getElementById('rate-modal'),
};

// Utility functions
function formatCurrency(value) {
    return new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'USD',
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
    }).format(value);
}

function formatPercent(value) {
    return `${(value * 100).toFixed(2)}%`;
}

async function fetchJSON(endpoint, options = {}) {
    const response = await fetch(`${API_BASE}${endpoint}`, {
        headers: {
            'Content-Type': 'application/json',
            ...options.headers,
        },
        ...options,
    });
    if (!response.ok) {
        throw new Error(`API error: ${response.status}`);
    }
    return response.json();
}

function parseCommaSeparated(value) {
    if (!value || !value.trim()) return [];
    return value.split(',').map(s => s.trim()).filter(s => s.length > 0);
}

function toCommaSeparated(arr) {
    return (arr || []).join(', ');
}

// Load blended discount rate
async function loadBlendedRate() {
    try {
        const data = await fetchJSON('/api/costs/blended-rate');
        
        elements.blendedRate.textContent = data.blended_discount_percentage;
        elements.totalUndiscounted.textContent = formatCurrency(data.total_undiscounted);
        elements.totalDiscounted.textContent = formatCurrency(data.total_discounted);
        elements.totalSavings.textContent = formatCurrency(data.total_savings);
    } catch (error) {
        console.error('Failed to load blended rate:', error);
        elements.blendedRate.textContent = 'Error';
    }
}

// Load available services
async function loadServices() {
    try {
        const data = await fetchJSON('/api/services');
        
        elements.serviceSelect.innerHTML = '<option value="">Select a service...</option>';
        
        data.services.forEach(service => {
            const option = document.createElement('option');
            option.value = service;
            option.textContent = service;
            elements.serviceSelect.appendChild(option);
        });
    } catch (error) {
        console.error('Failed to load services:', error);
        elements.serviceSelect.innerHTML = '<option value="">Error loading services</option>';
    }
}

// Format criteria as readable tags
function formatCriteria(discount) {
    const parts = [];
    
    if (discount.service_codes && discount.service_codes.length > 0) {
        parts.push(`<span class="criteria-group"><span class="criteria-label">Services:</span> ${discount.service_codes.join(', ')}</span>`);
    }
    
    if (discount.instance_type_families && discount.instance_type_families.length > 0) {
        parts.push(`<span class="criteria-group"><span class="criteria-label">Instance Types:</span> ${discount.instance_type_families.join(', ')}</span>`);
    }
    
    if (discount.operating_systems && discount.operating_systems.length > 0) {
        parts.push(`<span class="criteria-group"><span class="criteria-label">OS:</span> ${discount.operating_systems.join(', ')}</span>`);
    }
    
    if (discount.regions && discount.regions.length > 0) {
        parts.push(`<span class="criteria-group"><span class="criteria-label">Regions:</span> ${discount.regions.join(', ')}</span>`);
    }
    
    return parts.length > 0 ? parts.join('<br>') : '<span class="criteria-all">All usage</span>';
}

// Action buttons HTML
function getActionButtons(type, id) {
    return `
        <div class="actions-cell">
            <button class="btn-icon edit" onclick="edit${type}(${id})" title="Edit">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/>
                    <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/>
                </svg>
            </button>
            <button class="btn-icon delete" onclick="delete${type}(${id})" title="Delete">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                    <line x1="10" y1="11" x2="10" y2="17"/>
                    <line x1="14" y1="11" x2="14" y2="17"/>
                </svg>
            </button>
        </div>
    `;
}

// Store current data for editing
let currentDiscounts = [];
let currentRates = [];

// Load discounts and rates tables
async function loadDiscountsAndRates() {
    try {
        const data = await fetchJSON('/api/discounts');
        
        currentDiscounts = data.discounts;
        currentRates = data.rates;
        
        // Render discounts
        const discountRows = data.discounts
            .sort((a, b) => b.discount_percentage - a.discount_percentage)
            .map(discount => `
                <tr>
                    <td>${discount.name}</td>
                    <td class="discount-value">${formatPercent(discount.discount_percentage)} off</td>
                    <td class="criteria-cell">${formatCriteria(discount)}</td>
                    <td>${getActionButtons('Discount', discount.id)}</td>
                </tr>
            `)
            .join('');
        
        elements.discountsBody.innerHTML = discountRows || '<tr><td colspan="4">No discounts configured</td></tr>';
        
        // Render rates
        const rateRows = data.rates
            .sort((a, b) => a.rate_per_unit - b.rate_per_unit)
            .map(rate => `
                <tr>
                    <td>${rate.name}</td>
                    <td class="rate-value">${formatCurrency(rate.rate_per_unit)}/unit</td>
                    <td class="criteria-cell">${formatCriteria(rate)}</td>
                    <td>${getActionButtons('Rate', rate.id)}</td>
                </tr>
            `)
            .join('');
        
        elements.ratesBody.innerHTML = rateRows || '<tr><td colspan="4">No rates configured</td></tr>';
    } catch (error) {
        console.error('Failed to load discounts and rates:', error);
        elements.discountsBody.innerHTML = '<tr><td colspan="4">Error loading discounts</td></tr>';
        elements.ratesBody.innerHTML = '<tr><td colspan="4">Error loading rates</td></tr>';
    }
}

// Load service-specific costs
async function loadServiceCosts(service) {
    if (!service) {
        elements.serviceUndiscounted.textContent = '$--';
        elements.serviceDiscounted.textContent = '$--';
        elements.serviceDiscountRate.textContent = '';
        return;
    }
    
    try {
        const [undiscountedData, discountedData] = await Promise.all([
            fetchJSON(`/api/costs/undiscounted?service=${encodeURIComponent(service)}`),
            fetchJSON(`/api/costs/discounted?service=${encodeURIComponent(service)}`),
        ]);
        
        elements.serviceUndiscounted.textContent = formatCurrency(undiscountedData.undiscounted_cost);
        elements.serviceDiscounted.textContent = formatCurrency(discountedData.discounted_cost);
        
        if (discountedData.discount_rate) {
            elements.serviceDiscountRate.textContent = `${formatPercent(discountedData.discount_rate)} discount applied`;
        } else {
            elements.serviceDiscountRate.textContent = 'No contracted discount';
        }
    } catch (error) {
        console.error('Failed to load service costs:', error);
        elements.serviceUndiscounted.textContent = 'Error';
        elements.serviceDiscounted.textContent = 'Error';
        elements.serviceDiscountRate.textContent = '';
    }
}

// -------------------- Modal Functions --------------------

function closeModalOnBackdrop(event, modalId) {
    if (event.target.id === modalId) {
        document.getElementById(modalId).classList.remove('active');
    }
}

// Discount Modal
function openDiscountModal(discount = null) {
    const modal = elements.discountModal;
    const title = document.getElementById('discount-modal-title');
    const form = document.getElementById('discount-form');
    
    form.reset();
    
    if (discount) {
        title.textContent = 'Edit Discount';
        document.getElementById('discount-id').value = discount.id;
        document.getElementById('discount-name').value = discount.name;
        document.getElementById('discount-percentage').value = discount.discount_percentage;
        document.getElementById('discount-services').value = toCommaSeparated(discount.service_codes);
        document.getElementById('discount-instance-types').value = toCommaSeparated(discount.instance_type_families);
        document.getElementById('discount-os').value = toCommaSeparated(discount.operating_systems);
        document.getElementById('discount-regions').value = toCommaSeparated(discount.regions);
    } else {
        title.textContent = 'Add Discount';
        document.getElementById('discount-id').value = '';
    }
    
    modal.classList.add('active');
}

function closeDiscountModal() {
    elements.discountModal.classList.remove('active');
}

async function saveDiscount(event) {
    event.preventDefault();
    
    const id = document.getElementById('discount-id').value;
    const data = {
        name: document.getElementById('discount-name').value,
        discount_percentage: parseFloat(document.getElementById('discount-percentage').value),
        service_codes: parseCommaSeparated(document.getElementById('discount-services').value),
        instance_type_families: parseCommaSeparated(document.getElementById('discount-instance-types').value),
        operating_systems: parseCommaSeparated(document.getElementById('discount-os').value),
        regions: parseCommaSeparated(document.getElementById('discount-regions').value),
    };
    
    try {
        if (id) {
            await fetchJSON(`/api/discounts/${id}`, { method: 'PUT', body: JSON.stringify(data) });
        } else {
            await fetchJSON('/api/discounts', { method: 'POST', body: JSON.stringify(data) });
        }
        
        closeDiscountModal();
        await refreshAll();
    } catch (error) {
        console.error('Failed to save discount:', error);
        alert('Failed to save discount. Please try again.');
    }
}

function editDiscount(id) {
    const discount = currentDiscounts.find(d => d.id === id);
    if (discount) {
        openDiscountModal(discount);
    }
}

async function deleteDiscount(id) {
    if (!confirm('Are you sure you want to delete this discount?')) return;
    
    try {
        await fetchJSON(`/api/discounts/${id}`, { method: 'DELETE' });
        await refreshAll();
    } catch (error) {
        console.error('Failed to delete discount:', error);
        alert('Failed to delete discount. Please try again.');
    }
}

// Rate Modal
function openRateModal(rate = null) {
    const modal = elements.rateModal;
    const title = document.getElementById('rate-modal-title');
    const form = document.getElementById('rate-form');
    
    form.reset();
    
    if (rate) {
        title.textContent = 'Edit Rate';
        document.getElementById('rate-id').value = rate.id;
        document.getElementById('rate-name').value = rate.name;
        document.getElementById('rate-per-unit').value = rate.rate_per_unit;
        document.getElementById('rate-services').value = toCommaSeparated(rate.service_codes);
        document.getElementById('rate-instance-types').value = toCommaSeparated(rate.instance_type_families);
        document.getElementById('rate-os').value = toCommaSeparated(rate.operating_systems);
        document.getElementById('rate-regions').value = toCommaSeparated(rate.regions);
    } else {
        title.textContent = 'Add Rate';
        document.getElementById('rate-id').value = '';
    }
    
    modal.classList.add('active');
}

function closeRateModal() {
    elements.rateModal.classList.remove('active');
}

async function saveRate(event) {
    event.preventDefault();
    
    const id = document.getElementById('rate-id').value;
    const data = {
        name: document.getElementById('rate-name').value,
        rate_per_unit: parseFloat(document.getElementById('rate-per-unit').value),
        service_codes: parseCommaSeparated(document.getElementById('rate-services').value),
        instance_type_families: parseCommaSeparated(document.getElementById('rate-instance-types').value),
        operating_systems: parseCommaSeparated(document.getElementById('rate-os').value),
        regions: parseCommaSeparated(document.getElementById('rate-regions').value),
    };
    
    try {
        if (id) {
            await fetchJSON(`/api/rates/${id}`, { method: 'PUT', body: JSON.stringify(data) });
        } else {
            await fetchJSON('/api/rates', { method: 'POST', body: JSON.stringify(data) });
        }
        
        closeRateModal();
        await refreshAll();
    } catch (error) {
        console.error('Failed to save rate:', error);
        alert('Failed to save rate. Please try again.');
    }
}

function editRate(id) {
    const rate = currentRates.find(r => r.id === id);
    if (rate) {
        openRateModal(rate);
    }
}

async function deleteRate(id) {
    if (!confirm('Are you sure you want to delete this rate?')) return;
    
    try {
        await fetchJSON(`/api/rates/${id}`, { method: 'DELETE' });
        await refreshAll();
    } catch (error) {
        console.error('Failed to delete rate:', error);
        alert('Failed to delete rate. Please try again.');
    }
}

// Refresh all data after changes
async function refreshAll() {
    await Promise.all([
        loadBlendedRate(),
        loadDiscountsAndRates(),
    ]);
    
    // Reload service costs if one is selected
    const selectedService = elements.serviceSelect.value;
    if (selectedService) {
        await loadServiceCosts(selectedService);
    }
}

// Event handlers
elements.serviceSelect.addEventListener('change', (e) => {
    loadServiceCosts(e.target.value);
});

// Initialize dashboard
async function init() {
    // Load all data in parallel
    await Promise.all([
        loadBlendedRate(),
        loadServices(),
        loadDiscountsAndRates(),
    ]);
}

// Start the app
init();
