<?php
// Указываем URL вашего Django-эндпоинта
$url = 'https://yourproject.tw1.ru/order/send-reminders/';

// Пытаемся выполнить GET-запрос к URL
$response = file_get_contents($url);

if ($response === false) {
    // Если произошла ошибка, запишем её в лог (необязательно)
    error_log("Cron job failed: Could not reach $url");
} else {
    // Опционально: можно записать ответ в лог для отладки
    // error_log("Cron job executed successfully. Response: " . $response);
}
?>