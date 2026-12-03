from django.db import models
from django.db.models import Avg
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator


class Categoria(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    descripcion = models.TextField(blank=True)

    def __str__(self):
        return self.nombre


class Pelicula(models.Model):
    titulo = models.CharField(max_length=200)
    director = models.CharField(max_length=100, blank=True)
    anio = models.IntegerField(null=True, blank=True)
    sinopsis = models.TextField(blank=True)
    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='peliculas'
    )
    imagen = models.URLField(max_length=500, blank=True, null=True, verbose_name="URL de imagen")

    def __str__(self):
        return self.titulo

    def promedio_calificacion(self):
        if hasattr(self, 'avg_calificacion'):
            return round(self.avg_calificacion, 1) if self.avg_calificacion else 0
        promedio = self.resenas.aggregate(Avg('calificacion'))['calificacion__avg']
        return round(promedio, 1) if promedio else 0

    def total_resenas(self):
        if hasattr(self, 'num_resenas'):
            return self.num_resenas
        return self.resenas.count()

    def total_comentarios(self):
        if hasattr(self, 'num_comentarios'):
            return self.num_comentarios
        return self.resenas.exclude(comentario__isnull=True).exclude(comentario__exact='').count()


class Resena(models.Model):
    pelicula = models.ForeignKey(Pelicula, on_delete=models.CASCADE, related_name='resenas')
    usuario = models.ForeignKey(User, on_delete=models.CASCADE, related_name='resenas')
    calificacion = models.IntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comentario = models.TextField(max_length=500)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-fecha_creacion']
        unique_together = ('pelicula', 'usuario')

    def __str__(self):
        return f"{self.usuario.username} - {self.pelicula.titulo} ({self.calificacion}★)"