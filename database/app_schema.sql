-- Служебные таблицы приложения «Красная книга Коми».
-- Приложение создаёт их само при первом запуске; файл нужен, если вы хотите
-- выполнить доработку БД вручную (phpMyAdmin → вкладка SQL, база RedBook).
-- Выполнять один раз: повторный запуск ALTER-команд завершится ошибкой «столбец уже существует».

CREATE TABLE IF NOT EXISTS `role` (
  `id_role` int NOT NULL AUTO_INCREMENT,
  `role_name` varchar(50) NOT NULL,
  PRIMARY KEY (`id_role`),
  UNIQUE KEY `uq_role_name` (`role_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS `user_account` (
  `user_id` int NOT NULL AUTO_INCREMENT,
  `login` varchar(64) NOT NULL,
  `password_hash` varchar(255) NOT NULL,
  `id_role` int NOT NULL,
  `is_blocked` tinyint(1) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `uq_user_login` (`login`),
  KEY `id_role` (`id_role`),
  CONSTRAINT `fk_redbook_user_role` FOREIGN KEY (`id_role`) REFERENCES `role` (`id_role`) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS `audit_log` (
  `audit_id` int NOT NULL AUTO_INCREMENT,
  `event_time` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `user_id` int DEFAULT NULL,
  `user_login` varchar(64) DEFAULT NULL,
  `action` varchar(100) NOT NULL,
  `object_info` varchar(500) DEFAULT NULL,
  PRIMARY KEY (`audit_id`),
  KEY `user_id` (`user_id`),
  KEY `event_time` (`event_time`),
  CONSTRAINT `fk_redbook_audit_user` FOREIGN KEY (`user_id`) REFERENCES `user_account` (`user_id`) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS `app_setting` (
  `setting_key` varchar(64) NOT NULL,
  `setting_value` text,
  PRIMARY KEY (`setting_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS `api_cache` (
  `species_id` int NOT NULL,
  `title` varchar(255) DEFAULT NULL,
  `extract_text` text,
  `image_data` mediumblob,
  `source_url` varchar(500) DEFAULT NULL,
  `fetched_at` datetime NOT NULL,
  PRIMARY KEY (`species_id`),
  CONSTRAINT `fk_redbook_cache_species` FOREIGN KEY (`species_id`) REFERENCES `species` (`species_id`) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS `import_registry` (
  `import_id` int NOT NULL AUTO_INCREMENT,
  `user_id` int DEFAULT NULL,
  `file_name` varchar(255) NOT NULL,
  `archive_path` varchar(500) DEFAULT NULL,
  `rows_total` int NOT NULL DEFAULT 0,
  `rows_imported` int NOT NULL DEFAULT 0,
  `imported_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`import_id`),
  KEY `user_id` (`user_id`),
  CONSTRAINT `fk_redbook_import_user` FOREIGN KEY (`user_id`) REFERENCES `user_account` (`user_id`) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Поля наблюдений: мягкое удаление и автор записи

ALTER TABLE `observation` ADD COLUMN `is_deleted` tinyint(1) NOT NULL DEFAULT 0;

ALTER TABLE `observation` ADD COLUMN `user_id` int DEFAULT NULL, ADD KEY `user_id` (`user_id`), ADD CONSTRAINT `fk_redbook_observation_user` FOREIGN KEY (`user_id`) REFERENCES `user_account` (`user_id`) ON DELETE SET NULL ON UPDATE CASCADE;

-- Справочник ролей
INSERT IGNORE INTO `role` (`id_role`, `role_name`) VALUES (1, 'Пользователь'), (2, 'Администратор');

-- Учётная запись администратора (логин admin, пароль admin).
-- Хэш создаётся приложением при первом запуске, поэтому вручную её добавлять не нужно.
