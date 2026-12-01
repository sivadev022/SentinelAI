FROM maven:3.9-eclipse-temurin-21 AS build

WORKDIR /workspace
COPY . ./
RUN chmod +x mvnw && ./mvnw -B -DskipTests package

FROM eclipse-temurin:21-jre

WORKDIR /app
RUN useradd --create-home --shell /usr/sbin/nologin sentinel
COPY --from=build /workspace/target/*.jar app.jar
RUN chown sentinel:sentinel app.jar

USER sentinel
EXPOSE 8081

ENTRYPOINT ["java", "-jar", "/app/app.jar"]
