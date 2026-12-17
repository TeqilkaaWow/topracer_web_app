// main.js — TopRace Z7

document.addEventListener('DOMContentLoaded', function () {
    // === 1. Авто-скрытие обычных алертов (не трогаем блок с паролем) ===
    const ALERT_LIFETIME_MS = 7000;
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach(alert => {
        // Пропускаем алерты, которые относятся к блоку временного пароля
        if (alert.closest('.temp-password-block') || alert.id === 'temp-password-value') return;
        setTimeout(() => {
            alert.style.transition = 'opacity 0.5s';
            alert.style.opacity = '0';
            setTimeout(() => alert.remove(), 500);
        }, ALERT_LIFETIME_MS);
    });

    // === 2. Форматирование телефона (визуальное) ===
    const phoneInputs = document.querySelectorAll('input[type="tel"]');
    phoneInputs.forEach(input => {
        input.addEventListener('input', function (e) {
            let value = e.target.value.replace(/\D/g, '');
            if (value.startsWith('8')) value = '7' + value.slice(1);
            if (value.length > 0) {
                if (value.length <= 1) value = '+' + value;
                else if (value.length <= 4) value = '+' + value[0] + ' (' + value.slice(1);
                else if (value.length <= 7) value = '+' + value[0] + ' (' + value.slice(1, 4) + ') ' + value.slice(4);
                else if (value.length <= 9) value = '+' + value[0] + ' (' + value.slice(1, 4) + ') ' + value.slice(4, 7) + '-' + value.slice(7);
                else value = '+' + value[0] + ' (' + value.slice(1, 4) + ') ' + value.slice(4, 7) + '-' + value.slice(7, 9) + '-' + value.slice(9, 11);
            }
            e.target.value = value;
        });
    });

    // === 3. Подсветка активного пункта нижней навигации ===
    const bottomNavItems = document.querySelectorAll('.bottom-nav-item');
    bottomNavItems.forEach(item => {
        item.addEventListener('click', function () {
            bottomNavItems.forEach(i => i.classList.remove('active'));
            this.classList.add('active');
        });
    });
});