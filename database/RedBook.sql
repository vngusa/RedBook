-- phpMyAdmin SQL Dump
-- version 5.2.0
-- https://www.phpmyadmin.net/
--
-- Хост: 127.0.0.1:3306
-- Время создания: Окт 02 2026 г., 08:56
-- Версия сервера: 8.0.30
-- Версия PHP: 7.4.30

SET SQL_MODE = "NO_AUTO_VALUE_ON_ZERO";
START TRANSACTION;
SET time_zone = "+00:00";


/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;

--
-- База данных: `RedBook`
--

-- --------------------------------------------------------

--
-- Структура таблицы `habitat`
--

CREATE TABLE `habitat` (
  `habitat_id` int NOT NULL,
  `habitat_name` varchar(255) NOT NULL,
  `landscape_type` varchar(255) DEFAULT NULL,
  `area` decimal(12,2) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- --------------------------------------------------------

--
-- Структура таблицы `observation`
--

CREATE TABLE `observation` (
  `observation_id` int NOT NULL,
  `observation_date` date NOT NULL,
  `observer_name` varchar(255) DEFAULT NULL,
  `coordinates` varchar(255) DEFAULT NULL,
  `specimen_count` int DEFAULT NULL,
  `species_id` int NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- --------------------------------------------------------

--
-- Структура таблицы `protected_area`
--

CREATE TABLE `protected_area` (
  `protected_area_id` int NOT NULL,
  `territory_name` varchar(255) NOT NULL,
  `creation_year` year DEFAULT NULL,
  `territory_area` decimal(12,2) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- --------------------------------------------------------

--
-- Структура таблицы `protection_measure`
--

CREATE TABLE `protection_measure` (
  `measure_id` int NOT NULL,
  `measure_name` varchar(255) NOT NULL,
  `responsible_organization` varchar(255) DEFAULT NULL,
  `start_date` date DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- --------------------------------------------------------

--
-- Структура таблицы `red_book_edition`
--

CREATE TABLE `red_book_edition` (
  `edition_id` int NOT NULL,
  `edition_number` int NOT NULL,
  `publication_year` year NOT NULL,
  `responsible_editor` varchar(255) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- --------------------------------------------------------

--
-- Структура таблицы `species`
--

CREATE TABLE `species` (
  `species_id` int NOT NULL,
  `species_name` varchar(255) NOT NULL,
  `rarity_category` varchar(100) DEFAULT NULL,
  `entry_date` date DEFAULT NULL,
  `population_size` int DEFAULT NULL,
  `species_description` text,
  `class_id` int NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- --------------------------------------------------------

--
-- Структура таблицы `species_habitat`
--

CREATE TABLE `species_habitat` (
  `species_id` int NOT NULL,
  `habitat_id` int NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- --------------------------------------------------------

--
-- Структура таблицы `species_protected_area`
--

CREATE TABLE `species_protected_area` (
  `species_id` int NOT NULL,
  `protected_area_id` int NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- --------------------------------------------------------

--
-- Структура таблицы `species_protection_measure`
--

CREATE TABLE `species_protection_measure` (
  `species_id` int NOT NULL,
  `measure_id` int NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- --------------------------------------------------------

--
-- Структура таблицы `species_red_book`
--

CREATE TABLE `species_red_book` (
  `species_id` int NOT NULL,
  `edition_id` int NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- --------------------------------------------------------

--
-- Структура таблицы `species_threat`
--

CREATE TABLE `species_threat` (
  `species_id` int NOT NULL,
  `threat_id` int NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- --------------------------------------------------------

--
-- Структура таблицы `taxonomic_class`
--

CREATE TABLE `taxonomic_class` (
  `class_id` int NOT NULL,
  `class_name` varchar(255) NOT NULL,
  `class_description` text
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- --------------------------------------------------------

--
-- Структура таблицы `threat`
--

CREATE TABLE `threat` (
  `threat_id` int NOT NULL,
  `threat_name` varchar(255) NOT NULL,
  `threat_description` text,
  `danger_level` varchar(100) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

--
-- Индексы сохранённых таблиц
--

--
-- Индексы таблицы `habitat`
--
ALTER TABLE `habitat`
  ADD PRIMARY KEY (`habitat_id`);

--
-- Индексы таблицы `observation`
--
ALTER TABLE `observation`
  ADD PRIMARY KEY (`observation_id`),
  ADD KEY `species_id` (`species_id`);

--
-- Индексы таблицы `protected_area`
--
ALTER TABLE `protected_area`
  ADD PRIMARY KEY (`protected_area_id`);

--
-- Индексы таблицы `protection_measure`
--
ALTER TABLE `protection_measure`
  ADD PRIMARY KEY (`measure_id`);

--
-- Индексы таблицы `red_book_edition`
--
ALTER TABLE `red_book_edition`
  ADD PRIMARY KEY (`edition_id`);

--
-- Индексы таблицы `species`
--
ALTER TABLE `species`
  ADD PRIMARY KEY (`species_id`),
  ADD KEY `class_id` (`class_id`);

--
-- Индексы таблицы `species_habitat`
--
ALTER TABLE `species_habitat`
  ADD PRIMARY KEY (`species_id`,`habitat_id`),
  ADD KEY `habitat_id` (`habitat_id`);

--
-- Индексы таблицы `species_protected_area`
--
ALTER TABLE `species_protected_area`
  ADD PRIMARY KEY (`species_id`,`protected_area_id`),
  ADD KEY `protected_area_id` (`protected_area_id`);

--
-- Индексы таблицы `species_protection_measure`
--
ALTER TABLE `species_protection_measure`
  ADD PRIMARY KEY (`species_id`,`measure_id`),
  ADD KEY `measure_id` (`measure_id`);

--
-- Индексы таблицы `species_red_book`
--
ALTER TABLE `species_red_book`
  ADD PRIMARY KEY (`species_id`,`edition_id`),
  ADD KEY `edition_id` (`edition_id`);

--
-- Индексы таблицы `species_threat`
--
ALTER TABLE `species_threat`
  ADD PRIMARY KEY (`species_id`,`threat_id`),
  ADD KEY `threat_id` (`threat_id`);

--
-- Индексы таблицы `taxonomic_class`
--
ALTER TABLE `taxonomic_class`
  ADD PRIMARY KEY (`class_id`);

--
-- Индексы таблицы `threat`
--
ALTER TABLE `threat`
  ADD PRIMARY KEY (`threat_id`);

--
-- AUTO_INCREMENT для сохранённых таблиц
--

--
-- AUTO_INCREMENT для таблицы `habitat`
--
ALTER TABLE `habitat`
  MODIFY `habitat_id` int NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT для таблицы `observation`
--
ALTER TABLE `observation`
  MODIFY `observation_id` int NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT для таблицы `protected_area`
--
ALTER TABLE `protected_area`
  MODIFY `protected_area_id` int NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT для таблицы `protection_measure`
--
ALTER TABLE `protection_measure`
  MODIFY `measure_id` int NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT для таблицы `red_book_edition`
--
ALTER TABLE `red_book_edition`
  MODIFY `edition_id` int NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT для таблицы `species`
--
ALTER TABLE `species`
  MODIFY `species_id` int NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT для таблицы `taxonomic_class`
--
ALTER TABLE `taxonomic_class`
  MODIFY `class_id` int NOT NULL AUTO_INCREMENT;

--
-- AUTO_INCREMENT для таблицы `threat`
--
ALTER TABLE `threat`
  MODIFY `threat_id` int NOT NULL AUTO_INCREMENT;

--
-- Ограничения внешнего ключа сохраненных таблиц
--

--
-- Ограничения внешнего ключа таблицы `observation`
--
ALTER TABLE `observation`
  ADD CONSTRAINT `observation_ibfk_1` FOREIGN KEY (`species_id`) REFERENCES `species` (`species_id`) ON DELETE CASCADE ON UPDATE CASCADE;

--
-- Ограничения внешнего ключа таблицы `species`
--
ALTER TABLE `species`
  ADD CONSTRAINT `species_ibfk_1` FOREIGN KEY (`class_id`) REFERENCES `taxonomic_class` (`class_id`) ON DELETE RESTRICT ON UPDATE CASCADE;

--
-- Ограничения внешнего ключа таблицы `species_habitat`
--
ALTER TABLE `species_habitat`
  ADD CONSTRAINT `species_habitat_ibfk_1` FOREIGN KEY (`species_id`) REFERENCES `species` (`species_id`) ON DELETE CASCADE ON UPDATE CASCADE,
  ADD CONSTRAINT `species_habitat_ibfk_2` FOREIGN KEY (`habitat_id`) REFERENCES `habitat` (`habitat_id`) ON DELETE CASCADE ON UPDATE CASCADE;

--
-- Ограничения внешнего ключа таблицы `species_protected_area`
--
ALTER TABLE `species_protected_area`
  ADD CONSTRAINT `species_protected_area_ibfk_1` FOREIGN KEY (`species_id`) REFERENCES `species` (`species_id`) ON DELETE CASCADE ON UPDATE CASCADE,
  ADD CONSTRAINT `species_protected_area_ibfk_2` FOREIGN KEY (`protected_area_id`) REFERENCES `protected_area` (`protected_area_id`) ON DELETE CASCADE ON UPDATE CASCADE;

--
-- Ограничения внешнего ключа таблицы `species_protection_measure`
--
ALTER TABLE `species_protection_measure`
  ADD CONSTRAINT `species_protection_measure_ibfk_1` FOREIGN KEY (`species_id`) REFERENCES `species` (`species_id`) ON DELETE CASCADE ON UPDATE CASCADE,
  ADD CONSTRAINT `species_protection_measure_ibfk_2` FOREIGN KEY (`measure_id`) REFERENCES `protection_measure` (`measure_id`) ON DELETE CASCADE ON UPDATE CASCADE;

--
-- Ограничения внешнего ключа таблицы `species_red_book`
--
ALTER TABLE `species_red_book`
  ADD CONSTRAINT `species_red_book_ibfk_1` FOREIGN KEY (`species_id`) REFERENCES `species` (`species_id`) ON DELETE CASCADE ON UPDATE CASCADE,
  ADD CONSTRAINT `species_red_book_ibfk_2` FOREIGN KEY (`edition_id`) REFERENCES `red_book_edition` (`edition_id`) ON DELETE CASCADE ON UPDATE CASCADE;

--
-- Ограничения внешнего ключа таблицы `species_threat`
--
ALTER TABLE `species_threat`
  ADD CONSTRAINT `species_threat_ibfk_1` FOREIGN KEY (`species_id`) REFERENCES `species` (`species_id`) ON DELETE CASCADE ON UPDATE CASCADE,
  ADD CONSTRAINT `species_threat_ibfk_2` FOREIGN KEY (`threat_id`) REFERENCES `threat` (`threat_id`) ON DELETE CASCADE ON UPDATE CASCADE;
COMMIT;

/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
